"""Offline tests only: actual R1 routing and synthetic HTTP, no native inference."""
import json,tempfile,unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import webui as w
from dev5.engine import Engine
from test_support import MockRuntime,OUTPUTS
import test_support as loop

MODELS=('qwen3.5:9b','gemma4:12b','qwen3.5:4b')
TAGS={m:'mock-'+m for m in MODELS}
def config(condition='hierarchy',mixed=False):
    return dict(condition=condition,consent='RUN '+condition.upper(),prompt='Compare the options in the records.',evidence='Evidence: A and B.',models=dict(l1=MODELS[0],l2=MODELS[1] if mixed else MODELS[0],l3=MODELS[2] if mixed else MODELS[0],single=MODELS[0]),caps=dict(w.DEFAULTS))

def outputs():
    x=deepcopy(OUTPUTS);x[1]['first']['sources']=['S1'];x[1]['second']['sources']=['S2'];x[3]['basis']=['S2'];return x

class Settings(unittest.TestCase):
    def test_source_integrity(self):self.assertEqual(w.verify_reference(),16)
    def test_fixed_methods(self):
        for f in ('ask','execute','run'):self.assertIs(getattr(w.ConfigurableEngine,f),getattr(Engine,f))
    def test_default_caps(self):
        a,t,cap=w.configuration(config(),TAGS);self.assertEqual(cap,8704);self.assertEqual(a.generation_budget,12288);self.assertEqual(a.max_calls,6)
        self.assertEqual([a.roles[r]['tokens'] for r in w.ROLES],[2048,1024,1024,1024,1536,2048]);self.assertEqual(t.references[0][1],t.objective)
    def test_custom_caps(self):
        b=config(mixed=True);b['caps']['l3']=4096;a,t,cap=w.configuration(b,TAGS);self.assertEqual(cap,14848);self.assertEqual(a.generation_budget,cap);self.assertEqual(a.roles['narrow']['model'],MODELS[2])
    def test_no_consent(self):
        b=config();b['consent']='';self.assertRaises(ValueError,w.configuration,b,TAGS)
    def test_unknown_model(self):
        b=config();b['models']['l2']='missing';self.assertRaises(ValueError,w.configuration,b,TAGS)
    def test_invalid_cap(self):
        b=config();b['caps']['l3']=8193;self.assertRaises(ValueError,w.configuration,b,TAGS)
    def test_same_task_both_conditions(self):
        a,t,_=w.configuration(config(),TAGS);a2,t2,_=w.configuration(config('single'),TAGS);self.assertEqual(t,t2);self.assertEqual(a2.max_calls,1)
    def test_default_exact_requests(self):
        a,t,_=w.configuration(config(),TAGS)
        original=deepcopy(a)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);d1=d/'original';d2=d/'adapted';r1=MockRuntime(d1,outputs());r2=MockRuntime(d2,outputs());Engine(original,d1,r1,t).run();w.ConfigurableEngine(a,d2,r2,t).run();self.assertEqual(r1.requests,r2.requests);self.assertEqual((d1/'delivery/answer.txt').read_bytes(),(d2/'delivery/answer.txt').read_bytes())
    def test_truncated_review_no_retry(self):
        a,t,_=w.configuration(config(),TAGS);x=outputs();x[4]=dict(done=True,done_reason='length',message={'role':'assistant','content':'{'},eval_count=1536)
        x[5]['basis']=['F1','F2']
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);rt=MockRuntime(d,x);r=w.ConfigurableEngine(a,d,rt,t).run();self.assertEqual(rt.calls,6);self.assertFalse(r['protocol_complete']);self.assertEqual(r['delivery'],'authored-final-unverified')

class HTTP(unittest.TestCase):
    setUp=loop.Loopback.setUp
    def dispatch(self,condition,mixed=False,nonthinking=False,fault=False):
        a,t,_=w.configuration(config(condition,mixed),TAGS);a.host=self.host;d=self.root/'run';d.mkdir();c=loop.StageFake
        if nonthinking:c.caps=['completion']
        def reply(h):
            if h.path!='/api/chat':return loop.Fake.do_POST(h)
            p=json.loads(h.rfile.read(int(h.headers['Content-Length'])));c.calls.append(p)
            if c.model and c.model!=p['model']:h.send_error(409);return
            c.model=p['model'];c.context=p['options']['num_ctx']
            if fault and len(c.calls)==4:h.send_error(500);return
            x=outputs()[len(c.calls)-1] if condition=='hierarchy' else dict(answer='single answer',limitations=[],basis=['S1'])
            h.reply(dict(model=p['model'],done=True,done_reason='stop',message=dict(role='assistant',content=json.dumps(x)),eval_count=20,prompt_eval_count=50,total_duration=1000000))
        paths=(self.root/'durable',self.root/'legacy')
        for folder in paths:folder.mkdir(mode=0o700)
        with patch.object(c,'do_POST',reply), w.Lease(a,paths=paths) as lease:
            rt=w.ManagedRuntime(a,d,lease);rt.begin(set(a.digests))
            if condition=='hierarchy':r=w.ConfigurableEngine(a,d,rt,t).run()
            else:r=w.run_single(a,d,rt,t,MODELS[0],2048)
            self.assertEqual(lease.marker.exists(),fault)
            self.assertEqual(lease.legacy_marker.exists(),fault)
        return r,rt,c,d
    def test_hierarchy_real_runtime(self):
        r,rt,c,d=self.dispatch('hierarchy');self.assertTrue(r['protocol_complete'],r);self.assertEqual(c.unloads,1);self.assertEqual(w.frozen_audit(d)['status'],'PASS');self.assertEqual(w.metrics(d)['output_tokens'],120)
    def test_mixed_models_owned_transitions(self):
        r,rt,c,d=self.dispatch('hierarchy',mixed=True);self.assertTrue(r['protocol_complete'],r);self.assertEqual([p['model'] for p in c.calls],[MODELS[i] for i in (0,1,2,2,1,0)]);self.assertEqual(c.unloads,5);self.assertEqual(w.frozen_audit(d)['status'],'PASS')
    def test_single(self):
        r,rt,c,d=self.dispatch('single');self.assertTrue(r['protocol_complete'],r);self.assertEqual(len(c.calls),1);self.assertEqual((d/'delivery/answer.txt').read_text(),'single answer');self.assertEqual(c.unloads,1)
    def test_nonthinking(self):
        r,rt,c,d=self.dispatch('hierarchy',nonthinking=True);self.assertTrue(r['protocol_complete'],r);self.assertTrue(all('think' not in p and 'tools' not in p for p in c.calls));self.assertEqual(c.unloads,1)
    def test_uncertainty_no_retry(self):
        r,rt,c,d=self.dispatch('hierarchy',fault=True);self.assertFalse(r['operational_success']);self.assertEqual(rt.calls,4);self.assertTrue(rt.lease.marker.exists());self.assertEqual(c.unloads,0);self.assertFalse((d/'delivery').exists())
class WebHTTP(unittest.TestCase):
    def test_handler_routes_and_consent(self):
        import threading,time,urllib.request,urllib.error
        from http.server import HTTPServer
        seen=[]
        def fake(body,session):
            seen.append((body,session));return {'result':{'operational_success':True},'output':'synthetic'}
        with patch.object(w,'installed',return_value=TAGS),patch.object(w,'execute',side_effect=fake),patch.object(w.recovery,'status',return_value={'state':'clear'}):
            with HTTPServer(('127.0.0.1',0),w.Handler) as server:
                server.authority=f'127.0.0.1:{server.server_port}';server.token='test-token';server.admission_deadline=time.monotonic()+60;server.halted=False;server.admission={'mock':True}
                th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
                try:
                    url='http://'+server.authority
                    with urllib.request.urlopen(url+'/') as r:html=r.read().decode();self.assertIn('test-token',html);self.assertIn('runH',html);self.assertIn('runS',html)
                    with urllib.request.urlopen(url+'/models') as r:self.assertEqual(json.load(r)['models'],TAGS)
                    for c in ('hierarchy','single'):
                        b=config(c);request=urllib.request.Request(url+'/run',data=json.dumps(b).encode(),headers={'Content-Type':'application/json','Origin':url,'X-Workbench-Token':'test-token'})
                        with urllib.request.urlopen(request) as r:self.assertEqual(json.load(r)['output'],'synthetic')
                    self.assertEqual([b['consent'] for b,_ in seen],['RUN HIERARCHY','RUN SINGLE'])
                    bad=urllib.request.Request(url+'/run',data=b'{}',headers={'Content-Type':'application/json','Origin':'http://example.invalid','X-Workbench-Token':'test-token'})
                    with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(bad)
                    self.assertEqual(e.exception.code,403);self.assertEqual(len(seen),2)
                finally:server.shutdown();th.join()
if __name__=='__main__':unittest.main()
