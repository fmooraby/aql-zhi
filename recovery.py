"""V2.2.11 user-authorized recovery after a verified reboot; no inference.
No privileged actions, no automatic replay, no arbitrary browser paths.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import incident as i
from runtime import sample, swap_rate, GIB, MIB, MAX_RESPONSE

PREPARE = 'PRESERVE INCIDENT BEFORE REBOOT'
RECOVER = 'VERIFY RECOVERY AFTER REBOOT'
QUIET = 30
DEADLINE = 150


def service_identity():
    fields = ('ActiveState','SubState','MainPID','InvocationID','ExecMainStartTimestampMonotonic','ControlGroup')
    args = ['systemctl','show','ollama.service'] + [x for k in fields for x in ('-p',k)]
    result = subprocess.run(args, check=True, capture_output=True, text=True, timeout=3)
    data = dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    i.require(all(data.get(k) for k in fields) and data['ActiveState']=='active' and data['SubState']=='running'
              and int(data['MainPID'])>1 and int(data['ExecMainStartTimestampMonotonic'])>0,
              'running system Ollama service identity required')
    i.require(len(data['InvocationID'])==32 and all(c in '0123456789abcdef' for c in data['InvocationID']) and int(data['InvocationID'],16)>0, 'invalid service invocation')
    pid = int(data['MainPID'])
    data['proc_start'] = Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
    data['boot_id'] = i.boot_id()
    return data


def residency():
    # Use the original bounded metadata worker; GET /api/ps only. No unload.
    result = subprocess.run([sys.executable,str(Path(__file__).with_name('runtime.py')),'--metadata-worker',i.HOST,'/api/ps'],
                            input=b'null',capture_output=True,timeout=12,check=True)
    i.require(len(result.stdout)<=MAX_RESPONSE,'oversize residency response')
    obj=json.loads(result.stdout)
    i.require(isinstance(obj,dict) and isinstance(obj.get('models'),list),'invalid residency response')
    return obj['models']


def process_visibility():
    runners=[]; unreadable=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit(): continue
        try:
            raw=(p/'cmdline').read_bytes().split(b'\0')
            name=os.path.basename(raw[0]).lower()
            if (b'ollama' in name and b'runner' in raw[1:]) or name in (b'llama-server',b'llama-server.exe'):
                runners.append(int(p.name))
        except (FileNotFoundError,ProcessLookupError): continue
        except OSError: unreadable.append(int(p.name))
    return dict(runners=sorted(runners),unreadable=sorted(unreadable))


def observe(lock,snap,boot,report,clock=time.monotonic,sleep=time.sleep):
    started=clock(); previous=None; quiet=None; provider=None
    while True:
        i.require(clock()-started<DEADLINE,'quiet window deadline exhausted')
        lock.assert_snapshot(snap)
        before=service_identity(); models=residency(); procs=process_visibility(); s=sample(); after=service_identity()
        lock.assert_snapshot(snap)
        i.require(i.boot_id()==boot and before==after and after['boot_id']==boot,'boot or provider changed')
        if provider is None: provider=after
        i.require(provider==after,'provider changed during observation')
        i.require(clock()-started<=DEADLINE,'quiet window deadline exhausted')
        report['samples'].append(dict(resource=s,service=after,models=models,processes=procs))
        i.require(models==[],'Ollama still has resident models; close other clients')
        i.require(procs==dict(runners=[],unreadable=[]),'runner present or incomplete process visibility')
        i.require(s['available_bytes']>=6*GIB and s['swap_pages']>=0,'resource guard: insufficient RAM or invalid counters')
        if previous is None: quiet=s['monotonic']
        else:
            elapsed=s['monotonic']-previous['monotonic']
            i.require(0<elapsed<=8,'resource sample gap or discontinuity')
            rate=swap_rate(previous,s); s['swap_bytes_per_second']=rate
            i.require(rate<=16*MIB,'resource guard: swap above 16 MiB/s')
            if s['swap_pages']!=previous['swap_pages']:
                quiet=s['monotonic'];report['quiet_resets'].append(quiet)
        if s['monotonic']-quiet>=QUIET:
            report['quiet_seconds']=s['monotonic']-quiet
            report['service']=provider
            return
        previous=s; sleep(1)


def status():
    with i.OperationLock() as lock:
        return i.status_for(lock.snapshot(),i.boot_id())


def act(action,body):
    i.require(isinstance(body,dict) and set(body)=={'consent','exclusive','fingerprint'},'invalid recovery request')
    i.require(action in ('prepare','recover') and body['exclusive'] is True and body['consent']==(PREPARE if action=='prepare' else RECOVER),'explicit incident-specific recovery consent and exclusive use required')
    with i.OperationLock() as lock:
        snap=lock.snapshot(); boot=i.boot_id(); current=i.status_for(snap,boot)
        i.require(body['fingerprint']==current['fingerprint'],'incident changed; refresh status and review')
        if action=='prepare':
            out=i.prepare_legacy(lock,snap,boot)
            return dict(status='HOLD retained; reboot required',archive=str(out),native_admission=False)
        i.require(current['state']=='ready','recovery requires a preserved incident and a verified different boot')
        original=i.marker_object(snap[0]); i.verify_preparation(lock,original)
        out,hashes=i.archive(lock,snap)
        report=dict(status='HOLD retained; recovery not yet verified',marker_sha256=hashes,incident_fingerprint=current['fingerprint'],current_boot=boot,previous_boot=i.marker_object(snap[0])['boot_id'],samples=[],quiet_resets=[],native_admission=False)
        try:
            observe(lock,snap,boot,report)
            lock.assert_snapshot(snap)
            i.require(i.boot_id()==boot and service_identity()==report['service'] and residency()==[] and process_visibility()==dict(runners=[],unreadable=[]),'final provider boundary changed')
            final=sample(); last=report['samples'][-1]['resource']
            i.require(service_identity()==report['service'] and i.boot_id()==boot,'provider or boot changed at final boundary')
            i.verify_preparation(lock,original)
            i.require(final['available_bytes']>=6*GIB and 0<final['monotonic']-last['monotonic']<=8 and final['swap_pages']==last['swap_pages'],'final resource boundary not quiet')
            # Before retirement, write the evidence and authorization durably.
            # A crash after retirement still leaves the verified decision intact.
            for name,h in hashes.items():
                i.require(i.digest(i.read_marker(out/name))==h,'archived marker changed')
            report['status']='RECOVERY VERIFIED; retirement authorized; native not admitted'
            report['final_resource']=final
            decision=i.encoded(report)
            i.write_bytes(out/'decision.json',decision)
            i.require((out/'decision.json').read_bytes()==decision,'decision evidence changed')
            lock.retire(snap)
        except BaseException as exc:
            report['status']='RECOVERY REFUSED; do not infer; inspect active marker and evidence'
            report['error']=str(exc) or type(exc).__name__
            i.write_bytes(out/'refusal.json',i.encoded(report))
            raise
        return dict(status='RECOVERY VERIFIED — ACTIVE MARKER RETIRED; NATIVE NOT ADMITTED',archive=str(out),decision_sha256=i.digest(decision),native_admission=False)
