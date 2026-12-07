#!/usr/bin/env python3
"""Local, manually admitted exploratory DEV5 R1 workbench (not pilot admission)."""
import argparse
import hashlib
import json
import os
import secrets
import signal
import sys
import time
import uuid
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ROOT=HERE
RUNS=Path.home()/'.local'/'state'/'aql-zhi'/'runs'
REFERENCE='daaf6babb4001f240aee590a44a02aa3a465d0a467f8b5544bab38fdc72611cc'  # historical manifest identity, not the public subset manifest
HOST='http://127.0.0.1:11434'
DEFAULT='qwen3.5:9b'
DEFAULTS={'l1_initial':2048,'l1_final':2048,'l2_plan':1024,'l2_review':1536,'l3':1024,'single':2048}
MODEL_KEYS=('l1','l2','l3','single')


def verify_reference(root=ROOT):
    """Verify the public source subset against its own distribution manifest."""
    manifest=root/'SOURCE-SHA256SUMS'
    expected=set()
    for line in manifest.read_text().splitlines():
        h,n=line.split('  ',1); rel=Path(n); p=root/rel
        if rel.is_absolute() or '..' in rel.parts or n in expected or p.resolve()!=p.absolute() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=h: raise ValueError('Source mismatch: '+n)
        expected.add(n)
    required={'webui.py','index.html','default_profile.json','managed_runtime.py','contracts.py','runtime.py','planner.py','schemas.py','stage2210/__init__.py','stage2210/broker_core.py','dev5/__init__.py','dev5/engine.py','dev5/protocol.py','dev5/audit.py','incident.py','recovery.py'}
    if expected!=required: raise ValueError('Public source inventory differs')
    return len(expected)

# No execution of the reference until its exact committed contents are checked.
sys.dont_write_bytecode=True
verify_reference()
sys.path.insert(0,str(ROOT))
from contracts import Task,require,digest
from runtime import Lease,validate,save,atomic,api,Stop
import recovery
from stage2210.broker_core import canonical
from managed_runtime import ManagedRuntime
from dev5.engine import Engine,ROLES
from dev5.protocol import schema,transport
from dev5.audit import inspect as frozen_audit


def installed():
    rows=api(HOST,'/api/tags')['models']
    return {r['name']:r['digest'] for r in rows if isinstance(r,dict) and isinstance(r.get('name'),str) and isinstance(r.get('digest'),str) and not r['name'].endswith(':cloud') and not r.get('remote_host') and not r.get('remote_model')}


def configuration(body,tags):
    require(type(body) is dict,'expected settings object')
    condition=body.get('condition'); require(condition in ('hierarchy','single'),'unknown condition')
    require(body.get('consent')=='RUN '+condition.upper(),'separate case consent required')
    prompt=body.get('prompt'); evidence=body.get('evidence','')
    require(type(prompt) is str and bool(prompt.strip()) and len(prompt.encode())<=12000,'prompt required; maximum 12,000 UTF-8 bytes')
    require(type(evidence) is str and len(evidence.encode())<=12000,'evidence maximum 12,000 UTF-8 bytes')
    models=body.get('models'); caps=body.get('caps')
    require(type(models) is dict and set(models)==set(MODEL_KEYS) and all(type(v) is str for v in models.values()),'invalid model selections')
    require(type(caps) is dict and set(caps)==set(DEFAULTS),'invalid cap selections')
    keys=MODEL_KEYS[:3] if condition=='hierarchy' else ('single',)
    require(all(type(models[k]) is str and models[k] in tags for k in keys),'selected model not installed locally')
    require(all(type(v) is int and 64<=v<=8192 for v in caps.values()),'each output cap must be 64–8192 tokens')
    a=SimpleNamespace(**json.loads((ROOT/'default_profile.json').read_text()))
    a.label='DEV5-R1-WEBUI-EXPLORATORY'; a.task=[]; a.role_config=None; a.expected_digests=None
    a.digests={models[k]:tags[models[k]] for k in keys}
    a.roles={}
    for role,m,c in [('manager-strategic','l1','l1_initial'),('coordinator-plan','l2','l2_plan'),('narrow','l3','l3'),('coordinator-review','l2','l2_review'),('final','l1','l1_final')]:
        a.roles[role]=dict(model=models[m],tokens=caps[c],context=a.context,think=False)
    a.max_calls=6 if condition=='hierarchy' else 1
    scheduled=sum(a.roles[r]['tokens'] for r in ROLES) if condition=='hierarchy' else caps['single']
    a.generation_budget=max(12288,scheduled); a.tokens=caps['single'] if condition=='single' else caps['l1_initial']
    validate(a)
    refs=[('prompt.txt',prompt)]
    if evidence.strip(): refs.append(('evidence.txt',evidence))
    task=Task.load(dict(id='WEBUI-EXPLORATORY',objective=prompt,constraints=[],references=[dict(id=k,content=v) for k,v in refs],deliverables=['answer.txt']))
    return a,task,scheduled


class ConfigurableEngine(Engine):
    """Only initialization differs: R1's registered-profile guard is replaced for this sandbox.
    The frozen ask, execute and run methods (including all prompts and routes) are inherited verbatim.
    """
    def __init__(self,a,d,rt,task):
        self.a,self.d,self.rt,self.task=a,Path(d),rt,task
        require(a.mode==['fixed-3l'] and a.max_calls==6 and a.max_tools==a.revisions==a.feedback_rounds==0 and a.breadth==1 and a.leaves==2,'fixed topology required')
        require(a.context==32768 and all(v['think'] is False and v['context']==a.context and v['model'] in a.digests and 64<=v['tokens']<=8192 for v in a.roles.values()),'invalid experimental role settings')
        require(a.generation_budget>=sum(a.roles[r]['tokens'] for r in ROLES) and len(task.deliverables)==1,'invalid allowance or deliverable')
        self.sources={f'S{i+1}':dict(id=f'S{i+1}',logical_name=k,sha256=digest(v.encode()),content=v) for i,(k,v) in enumerate(task.references)}
        require(self.sources,'source inventory required'); self.spent=0; self.rows=[]; self.draft=None; self.final=None
        self.d.mkdir(exist_ok=True); require(not (self.d/'dev5-start.json').exists(),'no resume/overwrite')
        save(self.d/'dev5-start.json',dict(contract='gvs5h-dev5-minimal-v1',classification='unregistered WebUI experiment; configurable initialization only',task=task.public(),source_inventory=self.sources,settings=vars(a)))


SINGLE_PROMPT='Use only supplied records and your own intellectual reasoning. No tools. Return exactly the specified JSON fields. Write your best complete answer to the original objective. Show checkable derivations, reconcile all material evidence and constraints, and distinguish established facts from uncertainties. State limitations and actual source IDs used.'

def single_request(task,model,cap):
    src=[dict(id=f'S{i+1}',logical_name=k,sha256=digest(v.encode()),content=v) for i,(k,v) in enumerate(task.references)]
    ctx=dict(task=dict(objective=task.objective,constraints=list(task.constraints),deliverables=list(task.deliverables)),sources=src)
    return dict(model=model,stream=False,keep_alive=-1,think=False,format=schema('final',[s['id'] for s in src]),options=dict(num_ctx=32768,num_predict=cap,temperature=0),messages=[dict(role='system',content=SINGLE_PROMPT),dict(role='user',content=canonical(ctx).decode())])


def run_single(a,d,rt,task,model,cap):
    p=single_request(task,model,cap); save(d/'single-request.json',p)
    body=None; normalized=None; error=None; nack=None; cleanup=False
    try:
        r=rt.request(p,'single-manager'); save(d/'single-response.json',r)
        raw=r.get('message',{}).get('content')
        if isinstance(raw,str):atomic(d/'single-raw.txt',raw)
        if type(r.get('eval_count')) is int and r['eval_count']>cap:raise Stop('provider generation cap exceeded')
        try: normalized=transport(r,p['format'])
        except Exception as e: nack=str(e); save(d/'single-nack.json',dict(error=nack))
        if normalized is not None: save(d/'single-normalized.json',normalized)
    except (Exception,KeyboardInterrupt) as e: error=str(e) or type(e).__name__
    finally:
        try:cleanup=rt.close() is True
        except (Exception,KeyboardInterrupt) as e:error=(error+'; ' if error else '')+(str(e) or type(e).__name__)
    clean=bool(cleanup and error is None and not rt.uncertain and not rt.stopped and not rt.lease.marker.exists())
    if clean and normalized is not None:
        body=normalized['answer']; atomic(d/'delivery'/'answer.txt',body)
    result=dict(operational_success=clean,protocol_complete=bool(body is not None),cleanup_verified=cleanup,uncertainty_marker_present=rt.lease.marker.exists(),physical_calls=rt.calls,delivery='authored-final-unverified' if body is not None else 'none',delivery_sha256=digest(body.encode()) if body is not None else None,final_limitations=normalized['limitations'] if normalized else None,error=error,structural_nack=nack)
    save(d/'result.json',result);return result


def metrics(d):
    rows=[]
    for f in sorted((d/'calls').glob('*.json')):
        rec=json.loads(f.read_text()); p=rec['request'];r=rec.get('response') or {}
        rows.append(dict(role=rec['role'],model=p['model'],cap=p['options']['num_predict'],input=r.get('prompt_eval_count'),output=r.get('eval_count'),termination=r.get('done_reason'),provider_seconds=r.get('total_duration',0)/1e9,wall_seconds=rec.get('wall_seconds'),status=rec.get('status')))
    return dict(calls=rows,input_tokens=sum(x['input'] or 0 for x in rows),output_tokens=sum(x['output'] or 0 for x in rows),counts_complete=all(type(x['input']) is int and type(x['output']) is int for x in rows),provider_seconds=sum(x['provider_seconds'] for x in rows))


def execute(body,session):
    # Recheck frozen source and installed digest selection at each fresh case.
    verify_reference(); tags=installed(); a,task,scheduled=configuration(body,tags)
    require(Path('/etc/fedora-release').is_file() and os.getuid()!=0,'native workbench requires ordinary Fedora owner')
    RUNS.mkdir(mode=0o700,parents=True,exist_ok=True); require(RUNS.resolve()==RUNS.absolute() and RUNS.stat().st_uid==os.getuid(),'unsafe output directory')
    d=RUNS/(time.strftime('%Y%m%d-%H%M%S')+'-'+body['condition']+'-'+uuid.uuid4().hex[:10]); d.mkdir(mode=0o700)
    started=time.monotonic(); result=None; rt=None; audit=None; error=None
    save(d/'case-consent.json',dict(classification='manual exploratory case, not registered calibration or comparative admission',software_version='2.2.11',case=d.name,owner_uid=os.getuid(),consent=body['consent'],settings=body,session_admission=session,model_digests=a.digests,reference_manifest=REFERENCE,public_manifest_sha256=hashlib.sha256((ROOT/'SOURCE-SHA256SUMS').read_bytes()).hexdigest(),scheduled_output_cap=scheduled))
    try:
        with Lease(a) as lease:
            try:
                rt=ManagedRuntime(a,d,lease); rt.begin(set(a.digests))
                for model,h in a.digests.items():
                    require(rt.tags[model]['digest']==h and 'completion' in rt.capabilities[model],'model identity/capability mismatch: '+model)
                if body['condition']=='hierarchy':
                    result=ConfigurableEngine(a,d,rt,task).run()
                    if all('thinking' in rt.capabilities[m] for m in a.digests):
                        audit=frozen_audit(d)
                    else:
                        audit=dict(status='NOT RUN',reason='Inherited Runtime omits think for models without advertised thinking; frozen R1 audit requires exact think:false wire equality. Raw and wire archives retained.')
                else:
                    result=run_single(a,d,rt,task,body['models']['single'],body['caps']['single'])
                    audit=dict(status='not independently qualified',classification='one-shot exploratory delivery; raw and wire records retained')
            finally:
                if rt is not None and not rt.close_attempted:rt.close()
    except (Exception,KeyboardInterrupt) as e:error=str(e) or type(e).__name__
    try:verify_reference()
    except Exception as e:error=str(e)
    m=metrics(d); m['operational_seconds']=time.monotonic()-started
    result=result or dict(operational_success=False,protocol_complete=False,delivery='none',physical_calls=rt.calls if rt else 0)
    if error: result=dict(result,operational_success=False,protocol_complete=False,error=error,delivery='none')
    output=''
    if result.get('operational_success') and result.get('delivery')!='none':
        f=d/'delivery'/'answer.txt'; output=f.read_text(); require(digest(f.read_bytes())==result['delivery_sha256'],'delivery hash mismatch')
    summary=dict(software_version='2.2.11',case=d.name,path=str(d),condition=body['condition'],scheduled_output_cap=scheduled,result=result,metrics=m,custody=audit,output=output,settings=body,model_digests=a.digests)
    save(d/'webui-summary.json',summary);return summary


class Handler(BaseHTTPRequestHandler):
    def send_data(self,status,data,kind):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
    def json(self,status,obj):self.send_data(status,json.dumps(obj,ensure_ascii=False,allow_nan=False).encode(),'application/json; charset=utf-8')
    def local(self):return self.headers.get('Host')==self.server.authority
    def do_GET(self):
        if not self.local():self.json(403,{'error':'local host required'});return
        if self.path=='/':self.send_data(200,(HERE/'index.html').read_text().replace('__CSRF__',self.server.token).encode(),'text/html; charset=utf-8')
        elif self.path=='/recovery-status':
            try:
                value=recovery.status(); value['session_halted']=self.server.halted or time.monotonic()>=self.server.admission_deadline
                self.json(200,value)
            except Exception as e:self.json(503,{'error':str(e),'state':'blocked'})
        elif self.path=='/models':
            try:self.json(200,{'models':installed(),'defaults':DEFAULTS,'default_model':DEFAULT})
            except Exception as e:self.json(503,{'error':str(e)})
        else:self.json(404,{'error':'not found'})
    def do_POST(self):
        if self.path not in ('/run','/recovery-prepare','/recover') or not self.local() or self.headers.get('Origin')!='http://'+self.server.authority or not secrets.compare_digest(self.headers.get('X-Workbench-Token',''),self.server.token) or self.headers.get('Content-Type')!='application/json':self.json(403,{'error':'local explicit request required'});return
        try:
            require(time.monotonic()<self.server.admission_deadline,'session admission expired; restart and explicitly admit a new session')
            n=int(self.headers.get('Content-Length','0'));require(0<n<=100000,'invalid request size')
            body=json.loads(self.rfile.read(n))
            if self.path!='/run':
                # Recovery never resumes inference in this session, even after success.
                self.server.halted=True
                verify_reference()
                self.json(200,recovery.act('prepare' if self.path=='/recovery-prepare' else 'recover',body));return
            require(not self.server.halted,'session stopped after operational failure or recovery; explicitly admit a new session')
            require(recovery.status()['state']=='clear','active incident HOLD; use recovery panel')
            try:result=execute(body,self.server.admission)
            except BaseException:
                self.server.halted=True
                raise
            if not result['result']['operational_success']:self.server.halted=True
            self.json(200,result)
        except (Exception,KeyboardInterrupt) as e:
            try:self.json(400,{'error':str(e) or type(e).__name__})
            except (BrokenPipeError,ConnectionResetError):pass


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['verify','serve','recovery-status','recovery-prepare','recover']);p.add_argument('--exclusive',action='store_true',help='confirm sole use for CLI recovery');p.add_argument('--recovery-only',action='store_true',help='serve the recovery UI with inference disabled');p.add_argument('--port',type=int,default=8765);args=p.parse_args()
    print('aql·zhi V2.2.11 maintenance release:',verify_reference(),'manifest entries verified; registered research HOLD unchanged.')
    if args.command=='verify':print('PASS; no native inference.');return
    require(Path('/etc/fedora-release').is_file() and os.getuid()!=0,'ordinary Fedora owner required')
    if args.command in ('recovery-status','recovery-prepare','recover'):
        value=recovery.status();print(json.dumps(value,indent=2))
        if args.command=='recovery-status':return
        require(args.exclusive,'CLI recovery requires --exclusive; close other Ollama clients')
        action='prepare' if args.command=='recovery-prepare' else 'recover'
        phrase=recovery.PREPARE if action=='prepare' else recovery.RECOVER
        consent=input('Type '+phrase+': ')
        print(json.dumps(recovery.act(action,dict(consent=consent,exclusive=True,fingerprint=value['fingerprint'])),indent=2));return
    require(1024<=args.port<=65535,'invalid port')
    if args.recovery_only:
        phrase='AUTHORIZE RECOVERY ONLY SESSION'
        print('Recovery-only session: inference is disabled. Close other Ollama clients. Each recovery action requires separate consent.')
    else:
        phrase='AUTHORIZE DEV5 WEBUI SESSION'
        print('Close other Ollama clients and leave server idle. This is a NEW manual exploratory session, not pilot admission. Each run requires separate consent. No retries; preserve uncertainty markers.')
    if input('Type '+phrase+': ')!=phrase:raise SystemExit('No admission granted.')
    with HTTPServer(('127.0.0.1',args.port),Handler) as server:
        server.authority=f'127.0.0.1:{args.port}';server.token=secrets.token_hex(32);server.admission_deadline=time.monotonic()+8*3600;server.halted=args.recovery_only
        server.admission=dict(id=uuid.uuid4().hex,owner_uid=os.getuid(),admitted_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),consent=phrase,expires_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(time.time()+8*3600)))
        print('Open http://'+server.authority+' (local only). '+('Recovery only; no inference admitted.' if args.recovery_only else 'Admission valid for 8 hours; individual runs still require consent.'),flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:print('\nWorkbench closed. Do not remove any uncertainty marker.')

if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_: (_ for _ in ()).throw(KeyboardInterrupt('SIGTERM')))
    main()
