"""Synthetic local HTTP test support; extracted from original R1 test fixtures."""
import json,time,tempfile,threading,unittest
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from contextlib import ExitStack
from runtime import Runtime,api,GIB,Stop,BudgetStop
OUTPUTS=[dict(draft='initial hypothesis only',assignment='investigate whole objective'),dict(first=dict(question='check capacity',sources=['S1','S2']),second=dict(question='check access',sources=['S3'])),dict(findings='partial result 42',limitations=['uncertain'],basis=['S1']),dict(findings='contrary result 17',limitations=[],basis=['S3']),dict(assessment='Both findings rejected; missing derivation and wrong inference.',limitations=['review may be wrong'],basis=['F1','F2','S1']),dict(answer='New independently authored answer',limitations=['unverified'],basis=['F1','F2','R1','S1'])]
def response(x):return dict(model='qwen3.5:9b',done=True,done_reason='stop',message=dict(role='assistant',content=json.dumps(x)),eval_count=20,prompt_eval_count=50)
class MockRuntime:
    def __init__(self,d,outputs=None,fail=None,cleanup=True):self.calls=0;self.wire=0;self.outputs=outputs or deepcopy(OUTPUTS);self.fail=fail;self.cleanup=cleanup;self.uncertain=self.stopped=False;self.lease=SimpleNamespace(marker=d/'marker');self.requests=[];self.closes=0
    def request(self,p,role):
        if self.fail==self.calls:raise BudgetStop('injected resource guard')
        self.requests.append(p); self.calls+=1; self.wire+=len(json.dumps(p).encode())+p['options']['num_predict']; x=self.outputs[self.calls-1]; return x if 'message' in x else response(x)
    def close(self):self.closes+=1;return self.cleanup

MODELS=['qwen3.5:9b','gemma4:12b','qwen3.5:4b','SparkLLM/Spark-X2.6-4B:q8_0']
class Fake(BaseHTTPRequestHandler):
    model=None; context=None; fault=None; calls=[]; unloads=0; caps=['completion','thinking']
    def log_message(self,*a): pass
    def reply(self,x):
        b=json.dumps(x).encode(); self.send_response(200); self.send_header('Content-Length',str(len(b))); self.end_headers()
        try: self.wfile.write(b)
        except (BrokenPipeError,ConnectionResetError): pass
    def do_GET(self):
        c=type(self)
        if self.path=='/redirect': self.send_response(302); self.send_header('Location','http://example.invalid/'); self.end_headers(); return
        if self.path=='/api/tags': self.reply({'models':[{'name':m,'digest':'mock-'+m,'size':GIB} for m in MODELS]})
        elif self.path=='/api/ps': self.reply({'models':[{'name':c.model,'digest':'mock-'+c.model if c.fault!='digest' else 'wrong','context_length':c.context if c.fault!='context' else 4096}] if c.model else []})
        elif self.path=='/api/version': self.reply({'version':'synthetic'})
        else: self.send_error(404)
    def do_POST(self):
        c=type(self); p=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path=='/api/show': self.reply({'capabilities':c.caps}); return
        if self.path=='/api/generate':
            c.unloads+=1
            if c.fault=='cleanup': self.send_error(500); return
            c.model=None; c.context=None; self.reply({'done':True}); return
        if self.path!='/api/chat': self.send_error(404); return
        c.calls.append(p)
        if c.model and c.model!=p['model']: self.send_error(409); return
        c.model=p['model']; c.context=p['options']['num_ctx']
        if c.fault=='http' or (c.fault=='http-after-plan' and len(c.calls)>1): self.send_error(500); return
        if c.fault=='schema': self.send_error(400); return
        if c.fault=='hang': time.sleep(2)
        self.send_error(500)  # tests supply their own /api/chat responses

class StageFake(Fake):
    pass

class Loopback(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.root=Path(self.temp.name); self.server=ThreadingHTTPServer(('127.0.0.1',0),StageFake); self.server.daemon_threads=True; th=threading.Thread(target=self.server.serve_forever,daemon=True); th.start(); self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown); self.stack=ExitStack(); self.addCleanup(self.stack.close); self.host=f'http://127.0.0.1:{self.server.server_port}'; StageFake.model=StageFake.context=StageFake.fault=None; StageFake.calls=[]; StageFake.unloads=0; StageFake.caps=['completion','thinking']; StageFake.scenario='complete'
        original=Runtime.window; real_sleep=time.sleep
        # Simulated host measurements and shortened wait windows; actual HTTP worker,
        # runtime request budgets, identity checks and owner cleanup are exercised.
        for p in [patch('runtime.sample',side_effect=lambda:dict(monotonic=time.monotonic(),available_bytes=40*GIB,swap_used_bytes=0,swap_pages=0)),patch('runtime.runner_pids',return_value=dict(visible_runner_pids=[],unreadable_processes=0)),patch.object(Runtime,'window',lambda rt,seconds,kind:original(rt,0,kind)),patch.object(Runtime,'get',lambda rt,ep,payload=None:api(rt.a.host,ep,payload,10)),patch('runtime.time',SimpleNamespace(monotonic=time.monotonic,sleep=lambda secs:real_sleep(min(secs,.02))))]: self.stack.enter_context(p)
