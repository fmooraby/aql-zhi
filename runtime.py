"""Native Ollama transport, cooperative exclusive ownership and bounded supervision.
Linux /proc required for live runs. No OpenCode dependency. Standard library only.
"""
import argparse
import contextlib
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.parse
import urllib.error

GIB = 1024**3
MIB = 1024**2
MAX_RESPONSE = 8 * MIB

class Stop(RuntimeError):
    """Do not retry or start another inference in this collection."""

class BudgetStop(Stop):
    """A bounded run stopped; may continue a collection only after safe cleanup."""

class OutputError(ValueError):
    """Completed transport, invalid model output; bounded semantic repair allowed."""


def save(path, obj):
    atomic(path, json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False))


def atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.stage-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
        d = os.open(path.parent, os.O_DIRECTORY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def host_url(host):
    if '://' not in host: host = 'http://' + host
    u = urllib.parse.urlsplit(host)
    try: local = u.hostname == 'localhost' or ipaddress.ip_address(u.hostname).is_loopback
    except (ValueError, TypeError): local = False
    if not local or u.scheme != 'http' or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:
        raise ValueError('only a local loopback HTTP Ollama endpoint is supported')
    # Normalize localhost to prevent separate cooperative locks for aliases.
    if u.hostname == 'localhost': return f'http://127.0.0.1:{u.port or 11434}'
    return host.rstrip('/')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None


def api(host, endpoint, payload=None, timeout=10):
    host = host_url(host)
    req = urllib.request.Request(host + endpoint, data=None if payload is None else json.dumps(payload, allow_nan=False).encode(), headers={'Content-Type':'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req, timeout=timeout) as r:
        raw = r.read(MAX_RESPONSE+1)
    if len(raw) > MAX_RESPONSE: raise ValueError('response exceeds byte limit')
    result = json.loads(raw)
    if not isinstance(result, dict) or result.get('error'): raise ValueError('invalid/error API response')
    return result


def sample():
    with open('/proc/meminfo') as f: mem = {line.split(':')[0]:int(line.split()[1])*1024 for line in f if ':' in line and line.split()[1].isdigit()}
    with open('/proc/vmstat') as f: vm = dict(line.split() for line in f)
    return {'monotonic':time.monotonic(),'available_bytes':mem['MemAvailable'], 'swap_used_bytes':mem['SwapTotal']-mem['SwapFree'], 'swap_pages':int(vm['pswpin'])+int(vm['pswpout'])}


def swap_rate(a,b):
    delta=b['swap_pages']-a['swap_pages']; elapsed=b['monotonic']-a['monotonic']
    if delta<0 or elapsed<=0: raise Stop('resource sample discontinuity')
    return delta*os.sysconf('SC_PAGE_SIZE')/elapsed


def runner_pids():
    """Best-effort process visibility; do not interpret inaccessible processes as proof of absence."""
    out=[]; inaccessible=0
    for p in Path('/proc').iterdir():
        if not p.name.isdigit(): continue
        try:
            raw=(p/'cmdline').read_bytes().split(b'\0')
            if raw:
                executable = raw[0].lower()
                name = os.path.basename(executable)
                # Current Ollama may use a bundled llama-server, not `ollama runner`.
                # Conservatively include standalone llama-server processes too.
                if (b'ollama' in executable and b'runner' in raw[1:]) or name in (b'llama-server', b'llama-server.exe'):
                    out.append(int(p.name))
        except PermissionError: inaccessible+=1
        except (FileNotFoundError, ProcessLookupError, OSError): pass
    return {'visible_runner_pids':sorted(out),'unreadable_processes':inaccessible}


def add_options(p):
    p.add_argument('--host',default=os.environ.get('OLLAMA_HOST','http://127.0.0.1:11434'))
    p.add_argument('--exclusive',action='store_true',help='confirm sole use of the local Ollama server; cooperative lock is not server-wide exclusion')
    p.add_argument('--context',type=int,default=16384)
    p.add_argument('--leaf-context',type=int,default=None,help='optional explicit leaf context ablation')
    p.add_argument('--tokens',type=int,default=2048)
    p.add_argument('--timeout',type=int,default=900)
    p.add_argument('--run-seconds',type=int,default=7200)
    p.add_argument('--max-calls',type=int,default=56)
    p.add_argument('--max-wire',type=int,default=250000,help='serialized request bytes + output allowance, NOT tokens')
    p.add_argument('--max-tools',type=int,default=32)
    p.add_argument('--settle',type=int,default=30,help='additional seconds before each question/configuration')
    p.add_argument('--preflight',type=int,default=30,help='separate stable sampled window before cold initial load')
    p.add_argument('--switch-settle',type=int,default=5,help='sampled interval after owned unload before next load')
    p.add_argument('--output-dir',type=Path,default=Path('gvs-runs'))


def validate(a):
    a.host=host_url(a.host)
    if not 4096<=a.context<=131072 or (a.leaf_context is not None and not 4096<=a.leaf_context<=131072): raise ValueError('context must be 4096–131072')
    if not 64<=a.tokens<a.context or (a.leaf_context and a.tokens>=a.leaf_context): raise ValueError('output cap must fit context')
    if not 1<=a.timeout<=3600 or not 1<=a.run_seconds<=86400 or not 1<=a.max_calls<=512 or not 1024<=a.max_wire<=10000000 or not 0<=a.max_tools<=256: raise ValueError('invalid execution budgets')
    if not 0<=a.settle<=600 or not 30<=a.preflight<=600 or not 1<=a.switch_settle<=600: raise ValueError('invalid windows; preflight >=30s, switch >=1s')


class Lease:
    def __init__(self,a):
        self.a=a
        # One cooperative lock per UID, intentionally across local ports and aliases.
        self.base=Path(f'/tmp/gvs5h-native-{os.getuid()}')
        self.base.mkdir(mode=0o700,exist_ok=True)
        st=self.base.lstat()
        if not self.base.is_dir() or self.base.is_symlink() or st.st_uid!=os.getuid() or st.st_mode & 0o077: raise Stop('unsafe lock directory')
        self.marker=self.base/'uncertain.json'; self.fd=None
    def __enter__(self):
        if not self.a.exclusive: raise Stop('live inference requires --exclusive after closing other Ollama clients (including OpenCode)')
        self.fd=os.open(self.base/'lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if self.marker.exists(): raise Stop(f'prior uncertain operation: {self.marker}; inspect and use recover.py, never auto-replay')
        except BaseException:
            os.close(self.fd); self.fd=None; raise
        return self
    def __exit__(self,*_):
        if self.fd is not None: os.close(self.fd); self.fd=None


class Runtime:
    def __init__(self,a,d,lease):
        self.a,self.d,self.lease=a,Path(d),lease
        self.d.mkdir(parents=True,exist_ok=True); (self.d/'calls').mkdir(exist_ok=True)
        self.start=time.monotonic(); self.calls=self.wire=self.tools=0; self.active=None; self.uncertain=False; self.stopped=False
        self.tags={}; self.events=[]; self.previous=None; self.reserve_final_wire=0; self.reserve_final_calls=0; self.reserve_final_seconds=0; self.capabilities={}
    def event(self,kind,**data):
        self.events.append({'kind':kind,'elapsed_seconds':time.monotonic()-self.start,**data}); save(self.d/'events.json',self.events)
    def get(self,ep,payload=None):
        try:
            with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
                proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--metadata-worker',self.a.host,ep],input=json.dumps(payload).encode(),stdout=out,stderr=err,timeout=12)
                if proc.returncode: err.seek(0); raise ValueError(err.read(1000).decode(errors='replace'))
                out.seek(0); raw=out.read(MAX_RESPONSE+1)
                if len(raw)>MAX_RESPONSE: raise ValueError('metadata too large')
                return json.loads(raw)
        except Exception as e: raise Stop(f'API {ep}: {e}') from e
    def loaded(self):
        result=self.get('/api/ps').get('models')
        if not isinstance(result,list) or any(not isinstance(m,dict) or not isinstance(m.get('name') or m.get('model'),str) for m in result): raise Stop('invalid residency response')
        return result
    def check_time(self):
        if self.stopped: raise Stop('collection already stopped')
        if time.monotonic()-self.start>=self.a.run_seconds-self.reserve_final_seconds: raise BudgetStop('run deadline or reserved synthesis time exhausted')
    def guard(self,previous=None):
        try: s=sample(); rate=swap_rate(previous,s) if previous else None
        except Exception as e:
            self.event('resource-observation-error',error=str(e)); raise Stop(f'resource observation failed: {e}') from e
        s['swap_bytes_per_second']=rate
        if s['available_bytes']<6*GIB or (rate is not None and rate>16*MIB):
            self.event('resource-stop',sample=s); raise Stop('resource guard: <6 GiB available or >16 MiB/s aggregate swap')
        return s
    def window(self,seconds,kind):
        # Keep the same uninterrupted quiet interval and hard resource guards.
        # Subthreshold swap activity resets the quiet timer, not inference.
        start=time.monotonic(); samples=[]; prev=None; error=None
        quiet_start=None; resets=[]; deadline=start+seconds+120
        try:
            while True:
                self.check_time()
                if self.loaded() or runner_pids()['visible_runner_pids']: raise Stop('empty residency and no visible runner required during settling; no foreign model will be unloaded')
                s=self.guard(prev); samples.append(s)
                self.check_time()
                now=time.monotonic()
                if now>deadline: raise Stop('stable window deadline exhausted; no inference admitted')
                if prev is None:
                    quiet_start=s['monotonic']
                elif s['swap_pages']!=prev['swap_pages']:
                    resets.append({'monotonic':s['monotonic'],'elapsed_seconds':s['monotonic']-start,'swap_pages_delta':s['swap_pages']-prev['swap_pages'],'swap_bytes_per_second':s['swap_bytes_per_second']})
                    quiet_start=s['monotonic']
                prev=s
                quiet_remaining=seconds-(s['monotonic']-quiet_start)
                if quiet_remaining<=0: break
                if now>=deadline: raise Stop('stable window deadline exhausted; no inference admitted')
                time.sleep(min(1,max(.001,min(quiet_remaining,deadline-now))))
            self.previous=prev
        except BaseException as exc:
            error=str(exc) or type(exc).__name__; raise
        finally:
            self.event(kind,duration_seconds=time.monotonic()-start,samples=samples,process_visibility=runner_pids(),error=error,quiet_window_required_seconds=seconds,max_extra_wait_seconds=120,quiet_resets=resets)
    def begin(self,models):
        if self.loaded(): raise Stop('pre-existing model residency; close other clients and arrange idle server manually')
        visibility=runner_pids()
        self.event('initial-process-visibility',**visibility)
        if visibility['visible_runner_pids']: raise Stop('visible runner despite empty API residency; investigate manually')
        tags=self.get('/api/tags').get('models',[])
        self.tags={x['name']:x for x in tags if isinstance(x,dict) and 'name' in x}
        if set(models)-self.tags.keys(): raise Stop('missing exact tags: '+', '.join(sorted(set(models)-self.tags.keys())))
        for model in sorted(models):
            if model.endswith(':cloud') or self.tags[model].get('remote_host') or self.tags[model].get('remote_model'): raise Stop('remote model refused')
            info=self.get('/api/show',{'model':model})
            if info.get('remote_host') or info.get('remote_model') or info.get('details',{}).get('remote_host'): raise Stop('remote model refused')
            if not isinstance(info.get('capabilities'),list): raise Stop('model capabilities unavailable: '+model)
            self.capabilities[model]=info['capabilities']
        save(self.d/'environment.json',{'capabilities':self.capabilities,'ollama':self.get('/api/version'),'models':{m:self.tags[m] for m in sorted(set(models))},'settings':vars_json(self.a),'platform':sys.platform})
        self.window(self.a.settle,'additional-settling'); self.window(self.a.preflight,'preflight')
    def mark(self,kind,model):
        save(self.lease.marker,{'kind':kind,'model':model,'host':self.a.host,'run':str(self.d.resolve()),'pid':os.getpid()})
    def clear(self):
        self.lease.marker.unlink(missing_ok=True)
        fd=os.open(self.lease.marker.parent,os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    def admit(self,model,context):
        self.check_time()
        if self.active==(model,context):
            loaded=self.loaded(); self.attest(model,context,loaded)
            self.guard(self.previous); return
        if self.active: self.unload(); self.window(self.a.switch_settle,'switch-settling')
        if self.loaded() or runner_pids()['visible_runner_pids']: raise Stop('foreign or lingering runner/residency before cold admission')
        s=self.guard(self.previous); size=self.tags[model].get('size')
        if type(size) is not int or size<=0: raise Stop('model size unavailable; cold admission refused')
        # Conservative heuristic, not a prediction of peak allocation. Actual KV geometry varies.
        estimate=int(size*1.25)+GIB+context*131072
        self.event('cold-admission',model=model,context=context,estimated_bytes=estimate,available_bytes=s['available_bytes'],floor_bytes=6*GIB)
        if s['available_bytes']<estimate+6*GIB: raise Stop('conservative cold admission refused; smaller explicit context/profile or more RAM required')
    def attest(self,model,context,loaded):
        if len(loaded)!=1: raise Stop('expected exactly one resident model')
        m=loaded[0]; expected=self.tags[model].get('digest')
        if (m.get('name') or m.get('model'))!=model or not expected or m.get('digest')!=expected or m.get('context_length')!=context:
            raise Stop('resident identity/digest/context differs or is unavailable')
    def request(self,payload,role):
        self.check_time(); model=payload['model']; context=payload['options']['num_ctx']; output=payload['options']['num_predict']
        payload=dict(payload)
        if 'think' in payload:
            requested=payload['think']; caps=self.capabilities.get(model,[])
            if requested not in (True,False): raise Stop('unsupported effort value')
            if 'thinking' not in caps:
                if requested is not False: raise Stop('thinking not advertised for '+model)
                payload.pop('think'); self.event('effort-not-applicable',model=model,role=role,requested=False,reason='no thinking capability advertised; explicitly omitted')
        if 'tools' in payload and 'tools' not in self.capabilities.get(model,[]): raise Stop('tools capability not advertised for '+model)
        wire=len(json.dumps(payload,ensure_ascii=False).encode())+output
        if self.calls+1+self.reserve_final_calls>self.a.max_calls or self.wire+wire+self.reserve_final_wire>self.a.max_wire: raise BudgetStop('physical request/wire budget or reserved final margin exhausted')
        # Byte-based conservative input estimate, not an exact tokenizer guarantee.
        if wire+512>context: raise BudgetStop('request too large for conservative byte-plus-output context estimate; no truncation attempted')
        try: self.admit(model,context)
        except Stop:
            if self.active: self.uncertain=True; self.stopped=True
            raise
        self.check_time()
        number=self.calls+1; f=self.d/'calls'/f'{number:04d}.json'
        self.calls=number; self.wire+=wire
        record={'role':role,'request':payload,'response':None,'wire_reservation':wire,'status':'pending','request_worker_started':False,'samples':[]}
        save(f,record); self.mark('inference',model)
        started=time.monotonic(); proc=None
        request_timeout=min(self.a.timeout, max(.01,self.a.run_seconds-self.reserve_final_seconds-(started-self.start)))
        try:
            with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                inp.write(json.dumps(payload).encode()); inp.seek(0)
                prev=self.guard(self.previous)
                proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--request-worker',self.a.host,str(request_timeout)],stdin=inp,stdout=out,stderr=err)
                record['request_worker_started']=True; save(f,record)
                while proc.poll() is None:
                    self.check_time()
                    if time.monotonic()-started>=request_timeout: raise Stop('physical request deadline exceeded')
                    time.sleep(.25); s=self.guard(prev); record['samples'].append(s); prev=s
                    if len(record['samples'])%20==0: save(f,record)
                self.previous=prev; self.check_time()
                if proc.returncode!=0:
                    err.seek(0); raise Stop('request worker failed: '+err.read(1000).decode(errors='replace'))
                out.seek(0); raw=out.read(MAX_RESPONSE+1)
                if len(raw)>MAX_RESPONSE: raise Stop('oversize worker response')
                response=json.loads(raw); record['response']=response
                if response.get('done') is not True or response.get('model')!=model or not isinstance(response.get('message'),dict): raise Stop('nonterminal or wrong-identity response')
                self.attest(model,context,self.loaded())
                prompt_count=response.get('prompt_eval_count'); output_count=response.get('eval_count')
                if type(prompt_count) is int and type(output_count) is int and prompt_count+output_count>context: raise Stop('reported token counts exceed attested context')
                self.active=(model,context); self.mark('owned-idle',model)
                record['status']='returned'; return response
        except BaseException as e:
            self.uncertain=True; self.stopped=True; record['status']='uncertain'; record['error']=str(e) or type(e).__name__
            if proc is not None and proc.poll() is None:
                proc.kill(); proc.wait(timeout=5)
            # Client cancellation is NOT proof server inference stopped. Leave persistent marker.
            raise
        finally:
            record['wall_seconds']=time.monotonic()-started; save(f,record)
    def unload(self):
        if self.uncertain: raise Stop('uncertain server activity; no unload attempted')
        if not self.active: return
        model,context=self.active; started=time.monotonic()
        # Only a completed, attested, exclusively owned request grants idle ownership.
        try:
            self.attest(model,context,self.loaded()); before=runner_pids(); self.mark('unloading',model)
            self.get('/api/generate',{'model':model,'prompt':'','stream':False,'keep_alive':0})
            deadline=time.monotonic()+60
            while True:
                remaining=self.loaded(); after=runner_pids()
                if not remaining and not after['visible_runner_pids']: break
                if time.monotonic()>=deadline: raise Stop('unload/visible runner exit not established')
                time.sleep(.25)
            self.active=None; self.clear(); self.previous=None
            self.event('owned-unload',model=model,duration_seconds=time.monotonic()-started,before=before,after=after)
        except BaseException:
            self.uncertain=True; self.stopped=True; raise
    def close(self):
        if self.uncertain:
            self.event('cleanup-refused',reason='client interruption or ambiguous ownership; manual recovery required'); return False
        try:
            self.unload()
            if self.loaded(): raise Stop('unexpected resident model at boundary')
            visibility=runner_pids()
            if visibility['visible_runner_pids']: raise Stop('visible runner remains at final boundary')
            self.event('final-boundary',residency=[],process_visibility=visibility); return True
        except Exception as e:
            self.event('cleanup-error',error=str(e)); return False
    def can_branch(self,minimum=6):
        return self.calls+minimum+1<=self.a.max_calls and self.wire+max(12000,self.reserve_final_wire)<self.a.max_wire and time.monotonic()-self.start<self.a.run_seconds-self.reserve_final_seconds


def vars_json(a):
    # V2.1 accepts multiple public task Paths and nested role configuration.
    def convert(v):
        if isinstance(v,Path): return str(v)
        if isinstance(v,dict): return {k:convert(x) for k,x in v.items()}
        if isinstance(v,(list,tuple)): return [convert(x) for x in v]
        return v
    return convert(vars(a))

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--request-worker':
        try: print(json.dumps(api(sys.argv[2],'/api/chat',json.load(sys.stdin),float(sys.argv[3])),allow_nan=False))
        except Exception as e: print(str(e),file=sys.stderr); sys.exit(1)
    elif len(sys.argv)==4 and sys.argv[1]=='--metadata-worker' and sys.argv[3] in ('/api/ps','/api/tags','/api/version','/api/show','/api/generate'):
        try: print(json.dumps(api(sys.argv[2],sys.argv[3],json.load(sys.stdin),10),allow_nan=False))
        except Exception as e: print(str(e),file=sys.stderr); sys.exit(1)
    else: sys.exit('internal request worker only')
