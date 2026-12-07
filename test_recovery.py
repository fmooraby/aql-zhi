"""Offline maintenance regression tests. No real Ollama or service operations."""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import incident as i
import recovery as r

BOOT1='11111111-1111-4111-8111-111111111111'
BOOT2='22222222-2222-4222-8222-222222222222'
LEGACY=i.encoded(dict(kind='inference',host=i.HOST,model='synthetic:1b',run='/synthetic/run',pid=42))

class Clock:
    t=0.
    def now(self): return self.t
    def sleep(self,seconds): self.t+=seconds

class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.paths=(root/'durable',root/'legacy')
        for p in self.paths:p.mkdir(mode=0o700)
        self.durable,self.legacy=(p/'uncertain.json' for p in self.paths)
        self.boot=BOOT1
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(i,'locations',return_value=self.paths))
        self.stack.enter_context(patch.object(i,'boot_id',side_effect=lambda:self.boot))
    def mark(self):
        with i.InferenceLock(SimpleNamespace(exclusive=True)) as lock: lock.mark(json.loads(LEGACY))
    def body(self,action):
        return dict(consent=r.PREPARE if action=='prepare' else r.RECOVER,exclusive=True,fingerprint=r.status()['fingerprint'])
    def prepare(self):
        i.write_bytes(self.legacy,LEGACY)
        return r.act('prepare',self.body('prepare'))
    def ready(self):
        self.mark();self.boot=BOOT2;self.legacy.unlink()
    def simulate(self,**kwargs):
        """Use a fake clock and provider, but the real observation and commit."""
        c=Clock();real=r.observe
        self.stack.enter_context(patch.object(r,'observe',side_effect=lambda lock,snap,boot,report:real(lock,snap,boot,report,clock=c.now,sleep=c.sleep)))
        self.stack.enter_context(patch.object(r,'service_identity',side_effect=kwargs.get('service',lambda:dict(boot_id=self.boot,MainPID='77',InvocationID='synthetic'))))
        self.stack.enter_context(patch.object(r,'residency',side_effect=kwargs.get('residency',lambda:[])))
        self.stack.enter_context(patch.object(r,'process_visibility',side_effect=kwargs.get('processes',lambda:dict(runners=[],unreadable=[]))))
        def sample():
            c.t+=.01
            return dict(monotonic=c.now(),available_bytes=kwargs.get('available',20*r.GIB),swap_used_bytes=0,swap_pages=kwargs.get('pages',lambda t:0)(c.t))
        self.stack.enter_context(patch.object(r,'sample',side_effect=sample))
        return c
    def assertHeld(self):self.assertTrue(self.durable.exists() or self.legacy.exists())

class Custody(Fixtures):
    def test_clean_owned_unload(self):
        with i.InferenceLock(SimpleNamespace(exclusive=True)) as lock:
            lock.mark(json.loads(LEGACY));self.assertEqual(self.durable.read_bytes(),self.legacy.read_bytes());self.assertEqual(json.loads(self.durable.read_bytes())['boot_id'],BOOT1)
            lock.mark(dict(json.loads(LEGACY),kind='owned-idle'));lock.mark(dict(json.loads(LEGACY),kind='unloading'));lock.clear_owned()
        self.assertEqual(r.status()['state'],'clear')
    def test_crash_guard_survives_tmp_loss(self):
        self.ready();self.assertTrue(self.durable.exists());self.assertEqual(r.status()['state'],'ready')
        with self.assertRaises(i.Hold):
            with i.InferenceLock(SimpleNamespace(exclusive=True)):pass
    def test_old_runtime_marker_blocks(self):
        i.write_bytes(self.legacy,LEGACY)
        self.assertEqual(r.status()['state'],'prepare-required')
        with self.assertRaises(i.Hold):
            with i.InferenceLock(SimpleNamespace(exclusive=True)):pass
    def test_lock_contention(self):
        with i.OperationLock():
            with self.assertRaises(BlockingIOError):r.status()
    def test_legacy_lock_contention(self):
        with open(self.paths[1]/'lock','wb') as f:
            os.fchmod(f.fileno(),0o600);fcntl.flock(f,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):r.status()
    def test_durable_lock_contention(self):
        with open(self.paths[0]/'lock','wb') as f:
            os.fchmod(f.fileno(),0o600);fcntl.flock(f,fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):r.status()
    def test_symlink_marker_refused(self):
        self.durable.symlink_to(self.paths[1]/'absent')
        with self.assertRaises(OSError):r.status()
        self.assertTrue(self.durable.is_symlink())
    def test_malformed_marker_refused(self):
        i.write_bytes(self.durable,b'not-json')
        with self.assertRaises(ValueError):r.status()
        self.assertEqual(self.durable.read_bytes(),b'not-json')
    def test_mismatched_mirror_requires_preparation(self):
        self.mark();i.write_bytes(self.legacy,LEGACY)
        self.assertEqual(r.status()['state'],'prepare-required')
        out=r.act('prepare',self.body('prepare'));p=Path(out['archive'])
        self.assertTrue((p/'durable-marker.json').exists());self.assertEqual((p/'legacy-marker.json').read_bytes(),LEGACY)
        self.assertEqual(self.legacy.read_bytes(),LEGACY)
    def test_prepare_preserves_legacy(self):
        out=self.prepare();p=Path(out['archive']);self.assertEqual((p/'legacy-marker.json').read_bytes(),LEGACY);self.assertEqual(self.legacy.read_bytes(),LEGACY)
        self.assertEqual(r.status()['state'],'reboot-required');self.assertFalse(out['native_admission'])
    def test_no_same_boot_recovery(self):
        self.mark()
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_no_unowned_clear(self):
        with i.InferenceLock(SimpleNamespace(exclusive=True)) as lock:
            with self.assertRaises(i.Hold):lock.clear_owned()
    def test_marker_write_failure_before_request(self):
        original=i.write_bytes
        def write(p,raw):
            if p==self.legacy:raise OSError('synthetic legacy disk fault')
            original(p,raw)
        with i.InferenceLock(SimpleNamespace(exclusive=True)) as lock,patch.object(i,'write_bytes',side_effect=write):
            with self.assertRaises(OSError):lock.mark(json.loads(LEGACY))
        self.assertHeld();self.assertEqual(r.status()['state'],'reboot-required')
    def test_retirement_failure_restores_durable(self):
        self.mark();snap=(self.durable.read_bytes(),self.legacy.read_bytes());orig=i.sync_dir
        count=0
        def sync(p):
            nonlocal count
            if p==self.paths[0] and count==0:count+=1;raise OSError('simulated fsync failure')
            orig(p)
        with i.OperationLock() as lock,patch.object(i,'sync_dir',side_effect=sync):
            with self.assertRaises(OSError):lock.retire(snap)
        self.assertEqual(self.durable.read_bytes(),snap[0]);self.assertEqual(self.legacy.read_bytes(),snap[1])

class Recovery(Fixtures):
    def test_new_boot_success(self):
        self.ready();raw=self.durable.read_bytes();self.simulate();out=r.act('recover',self.body('recover'));p=Path(out['archive']);self.assertEqual((p/'durable-marker.json').read_bytes(),raw)
        decision=json.loads((p/'decision.json').read_bytes());self.assertGreaterEqual(decision['quiet_seconds'],30);self.assertNotEqual(decision['previous_boot'],decision['current_boot']);self.assertFalse(out['native_admission']);self.assertEqual(out['decision_sha256'],i.digest((p/'decision.json').read_bytes()));self.assertEqual(r.status()['state'],'clear')
    def test_legacy_recovery_after_reboot(self):
        prep=self.prepare();self.boot=BOOT2;self.legacy.unlink();self.simulate();out=r.act('recover',self.body('recover'));self.assertEqual(r.status()['state'],'clear');self.assertEqual((Path(prep['archive'])/'legacy-marker.json').read_bytes(),LEGACY);self.assertFalse(out['native_admission'])
    def test_legacy_remains_after_reboot(self):
        self.prepare();self.boot=BOOT2;self.simulate();r.act('recover',self.body('recover'));self.assertFalse(self.legacy.exists());self.assertFalse(self.durable.exists())
    def test_preparation_tampering_refused(self):
        prep=self.prepare();self.boot=BOOT2;self.legacy.unlink();i.write_bytes(Path(prep['archive'])/'legacy-marker.json',b'changed');self.simulate()
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_stale_fingerprint(self):
        self.ready();b=self.body('recover');b['fingerprint']='wrong';self.simulate()
        with self.assertRaises(i.Hold):r.act('recover',b)
        self.assertHeld()
    def test_wrong_consent(self):
        self.ready();b=self.body('recover');b['consent']='RUN SINGLE'
        with self.assertRaises(i.Hold):r.act('recover',b)
        self.assertHeld()
    def test_exclusive_required(self):
        self.ready();b=self.body('recover');b['exclusive']=False
        with self.assertRaises(i.Hold):r.act('recover',b)
        self.assertHeld()
    def test_foreign_residency(self):
        self.ready();self.simulate(residency=lambda:[{'name':'foreign'}])
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_runner_present(self):
        self.ready();self.simulate(processes=lambda:dict(runners=[777],unreadable=[]))
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_incomplete_visibility(self):
        self.ready();self.simulate(processes=lambda:dict(runners=[],unreadable=[777]))
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_low_ram(self):
        self.ready();self.simulate(available=5*r.GIB)
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_high_swap(self):
        self.ready();self.simulate(pages=lambda t:int(t*1000000))
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_small_swap_resets_window(self):
        self.ready();self.simulate(pages=lambda t:1 if t>10 else 0);out=r.act('recover',self.body('recover'));report=json.loads((Path(out['archive'])/'decision.json').read_bytes());self.assertTrue(report['quiet_resets']);self.assertGreaterEqual(report['quiet_seconds'],30)
    def test_continuous_small_swap_times_out(self):
        self.ready();self.simulate(pages=lambda t:int(t))
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_service_change(self):
        self.ready();n=iter(range(10000));self.simulate(service=lambda:dict(boot_id=self.boot,MainPID=str(next(n))))
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_archive_write_failure_retains_guard(self):
        self.ready();self.simulate();original=i.write_bytes
        def write(p,raw):
            if p.name=='decision.json':raise OSError('synthetic full disk')
            original(p,raw)
        with patch.object(i,'write_bytes',side_effect=write):
            with self.assertRaises(OSError):r.act('recover',self.body('recover'))
        self.assertHeld()
    def test_marker_change_during_observation(self):
        self.ready();old=self.durable.read_bytes()
        def changed():i.write_bytes(self.durable,old+b' ');return []
        self.simulate(residency=changed)
        with self.assertRaises(i.Hold):r.act('recover',self.body('recover'))
        self.assertHeld()

class WebRoutes(unittest.TestCase):
    def test_recovery_routes_authorization_and_session_halt(self):
        import threading,time,urllib.request,urllib.error
        from http.server import HTTPServer
        import webui as w
        state=dict(state='ready',fingerprint='mock',message='HOLD')
        with patch.object(w.recovery,'status',return_value=state),patch.object(w.recovery,'act',return_value={'status':'verified','native_admission':False}) as act,patch.object(w,'execute') as execute:
            with HTTPServer(('127.0.0.1',0),w.Handler) as server:
                server.authority=f'127.0.0.1:{server.server_port}';server.token='test-token';server.admission_deadline=time.monotonic()+60;server.halted=False;server.admission={}
                th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
                try:
                    url='http://'+server.authority
                    def post(path,origin=None,token='test-token'):
                        req=urllib.request.Request(url+path,data=b'{}',headers={'Content-Type':'application/json','Origin':origin or url,'X-Workbench-Token':token})
                        with urllib.request.urlopen(req) as resp:return json.load(resp)
                    for path,origin,token,code in [('/recover','http://bad.invalid','test-token',403),('/recover',url,'wrong',403),('/run',url,'test-token',400)]:
                        with self.assertRaises(urllib.error.HTTPError) as e:post(path,origin,token)
                        self.assertEqual(e.exception.code,code)
                    act.assert_not_called();execute.assert_not_called()
                    with urllib.request.urlopen(url+'/recovery-status') as resp:self.assertEqual(json.load(resp)['state'],'ready')
                    self.assertFalse(post('/recover')['native_admission']);self.assertTrue(server.halted);act.assert_called_once_with('recover',{})
                    state['state']='clear'
                    with self.assertRaises(urllib.error.HTTPError) as e:post('/run')
                    self.assertEqual(e.exception.code,400);execute.assert_not_called()
                finally:server.shutdown();th.join()

if __name__=='__main__':unittest.main()
