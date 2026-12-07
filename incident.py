"""Operational incident custody for V2.2.11 (no model calls).
A durable guard and the historical /tmp guard share cooperative exclusion.
Only a verified new boot can retire an interrupted-operation guard.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
import uuid

HOST = 'http://127.0.0.1:11434'
FORMAT = 'aql-zhi-operational-v1'
MAX_MARKER = 64 * 1024

class Hold(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise Hold(message)


def boot_id():
    value = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    require(str(uuid.UUID(value)) == value, 'invalid boot identity')
    return value


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def directory(path, private=False):
    path = Path(path)
    s = path.lstat()
    require(path.is_absolute() and path.resolve() == path and stat.S_ISDIR(s.st_mode)
            and s.st_uid == os.getuid() and not s.st_mode & (0o077 if private else 0o022),
            'unsafe state directory: ' + str(path))
    return s


def ensure_dir(path, private=False):
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    else:
        sync_dir(path.parent)
    directory(path, private)


def locations():
    # Fixed per-user location; not configurable through browser requests.
    home = Path.home()
    directory(home)
    path = home
    for name in ('.local', 'state', 'aql-zhi', 'recovery'):
        path = path / name
        ensure_dir(path, private=(name == 'recovery'))
    legacy = Path(f'/tmp/gvs5h-native-{os.getuid()}')
    ensure_dir(legacy, private=True)
    return path, legacy


def identity(s):
    return (s.st_dev, s.st_ino, s.st_uid, s.st_mode, s.st_nlink, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def safe_file(s):
    return (stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and s.st_nlink == 1
            and not s.st_mode & 0o077)


def read_marker(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as f:
        before = os.fstat(f.fileno())
        require(safe_file(before) and before.st_size <= MAX_MARKER, 'unsafe marker file')
        raw = f.read(MAX_MARKER + 1)
        require(len(raw) <= MAX_MARKER and identity(before) == identity(os.fstat(f.fileno())) == identity(path.lstat()), 'marker changed during read')
    return raw


def encoded(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode()


def write_bytes(path, raw):
    fd, name = tempfile.mkstemp(prefix='.stage-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class OperationLock:
    """Both locks are held for inference or recovery; never remove lock files."""
    def __init__(self, paths=None):
        self.root, self.base = paths if paths is not None else locations()
        self.marker = self.root / 'uncertain.json'
        self.legacy_marker = self.base / 'uncertain.json'
        self.locks = []

    def __enter__(self):
        try:
            for folder in (self.base, self.root):
                directory(folder, True)
                p = folder / 'lock'
                fd = os.open(p, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
                self.locks.append((p, fd))
                require(safe_file(os.fstat(fd)), 'unsafe cooperative lock')
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.check()
            return self
        except BaseException:
            self.__exit__()
            raise

    def check(self):
        require(len(self.locks) == 2, 'exclusive locks not held')
        for p, fd in self.locks:
            directory(p.parent, True)
            s = os.fstat(fd)
            require(safe_file(s) and identity(s) == identity(p.lstat()), 'cooperative lock changed')

    def __exit__(self, *_):
        while self.locks:
            _, fd = self.locks.pop()
            os.close(fd)

    def snapshot(self):
        self.check()
        return (read_marker(self.marker), read_marker(self.legacy_marker))

    def assert_snapshot(self, snap):
        require(self.snapshot() == snap, 'incident changed; HOLD retained')

    def retire(self, snap):
        # Persistent guard is always removed last. Call only after independently
        # verified owned unload or a verified recovery decision. Roll back on I/O failure.
        self.assert_snapshot(snap)
        require(snap[0] is not None, 'durable guard missing')
        try:
            if snap[1] is not None:
                self.legacy_marker.unlink()
                sync_dir(self.base)
            require(read_marker(self.marker) == snap[0], 'durable guard changed')
            self.marker.unlink()
            sync_dir(self.root)
        except BaseException:
            # Best effort if storage itself is failing; never report success.
            for p, raw in zip((self.marker, self.legacy_marker), snap):
                if raw is not None and not os.path.lexists(p):
                    write_bytes(p, raw)
            raise


class InferenceLock(OperationLock):
    """Normal runtime admission never grants a recovery exception."""
    def __init__(self, a, paths=None):
        self.a = a
        self.owned = None
        super().__init__(paths)

    def __enter__(self):
        require(self.a.exclusive, 'live inference requires exclusive use; close all other Ollama clients')
        super().__enter__()
        try:
            require(self.snapshot() == (None, None), 'prior uncertain operation; use the recovery panel or recovery command; never auto-replay')
            return self
        except BaseException:
            self.__exit__()
            raise

    def mark(self, obj):
        self.check()
        expected = (self.owned, self.owned)
        self.assert_snapshot(expected)
        raw = encoded(dict(obj, format=FORMAT, boot_id=boot_id()))
        require(len(raw) <= MAX_MARKER, 'oversize incident marker')
        # Before sending a native request, persist the guard on disk. Keep the
        # original /tmp guard for compatibility with the old cooperative runtime.
        write_bytes(self.marker, raw)
        write_bytes(self.legacy_marker, raw)
        self.owned = raw

    def clear_owned(self):
        require(self.owned is not None, 'no verified owned marker')
        self.retire((self.owned, self.owned))
        self.owned = None


def marker_object(raw):
    if raw is None:
        return None
    obj = json.loads(raw)
    require(isinstance(obj, dict), 'invalid marker; preserve it and seek maintainer assistance')
    # A reboot terminates all local processes, but only the workbench's fixed
    # endpoint is supported by the recovery verifier.
    require(obj.get('host') == HOST, 'unsupported incident endpoint; HOLD retained')
    require(obj.get('kind') in ('inference','owned-idle','unloading','legacy-import'), 'unsupported marker kind; HOLD retained')
    if obj.get('format') == FORMAT:
        b = obj.get('boot_id')
        require(isinstance(b, str) and str(uuid.UUID(b)) == b, 'invalid marker boot identity')
    return obj


def status_for(snap, current_boot):
    durable, legacy = snap
    fingerprint = digest(encoded([digest(raw) if raw is not None else None for raw in snap]))
    if durable is None and legacy is None:
        return dict(state='clear', fingerprint=fingerprint, message='No active incident marker. Fresh case consent and normal admission still required.')
    d, l = marker_object(durable), marker_object(legacy)
    linked = (legacy is None or durable == legacy or
              (d is not None and d.get('kind') == 'legacy-import' and d.get('legacy_sha256') == digest(legacy)))
    if d is None or d.get('format') != FORMAT or not linked:
        return dict(state='prepare-required', fingerprint=fingerprint, message='HOLD: preserve existing incident in durable storage before reboot. No marker will be removed.')
    if d['boot_id'] == current_boot:
        return dict(state='reboot-required', fingerprint=fingerprint, message='HOLD: incident is durable. Close other Ollama clients, save work and reboot Fedora normally. Then return to recovery.')
    return dict(state='ready', fingerprint=fingerprint, message='HOLD: new boot detected. Verify idle provider and sustained resource stability before retiring this incident.')


def archive(lock, snap):
    lock.assert_snapshot(snap)
    history = lock.root / 'history'
    ensure_dir(history, True)
    out = Path(tempfile.mkdtemp(prefix='incident-', dir=history))
    sync_dir(history)
    directory(out, True)
    hashes = {}
    for name, raw in zip(('durable-marker.json', 'legacy-marker.json'), snap):
        if raw is not None:
            write_bytes(out / name, raw)
            hashes[name] = digest(raw)
    return out, hashes


def prepare_legacy(lock, snap, current_boot):
    require(status_for(snap, current_boot)['state'] == 'prepare-required', 'incident does not require preparation')
    out, hashes = archive(lock, snap)
    preparation=encoded(dict(status='HOLD retained; new reboot required', boot_id=current_boot, marker_sha256=hashes, native_admission=False))
    write_bytes(out / 'preparation.json', preparation)
    lock.assert_snapshot(snap)
    require(boot_id() == current_boot, 'boot changed')
    # Archive every previous marker byte before replacing a durable guard. The
    # legacy guard remains untouched, even if old/bootless or mismatched.
    obj = dict(format=FORMAT, kind='legacy-import', host=HOST, boot_id=current_boot,
               legacy_sha256=digest(snap[1]) if snap[1] is not None else None,
               preparation_archive=out.name, preparation_sha256=digest(preparation))
    write_bytes(lock.marker, encoded(obj))
    return out


def verify_preparation(lock, obj):
    if obj.get('kind') != 'legacy-import':
        return
    name = obj.get('preparation_archive')
    require(isinstance(name,str) and name.startswith('incident-') and Path(name).name==name,'invalid preparation reference')
    directory(lock.root/'history',True)
    out=lock.root/'history'/name
    directory(out,True)
    raw=read_marker(out/'preparation.json')
    require(raw is not None and digest(raw)==obj.get('preparation_sha256'),'preparation evidence missing or changed')
    prep=json.loads(raw)
    require(prep.get('boot_id')==obj['boot_id'] and prep.get('native_admission') is False,'preparation boot evidence mismatch')
    hashes=prep.get('marker_sha256')
    require(isinstance(hashes,dict) and hashes and set(hashes)<= {'durable-marker.json','legacy-marker.json'},'invalid archive inventory')
    for name,h in hashes.items():
        original=read_marker(out/name)
        require(original is not None and digest(original)==h,'original incident archive missing or changed')
    require(hashes.get('legacy-marker.json')==obj.get('legacy_sha256'),'legacy archive mismatch')
