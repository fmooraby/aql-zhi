"""Fixed six-call DEV5 route; injected Runtime seam, no authorization interface."""
from pathlib import Path
from copy import deepcopy
import json,time
from contracts import require,digest
from runtime import save,atomic,Stop,BudgetStop
from stage2210.broker_core import canonical
from .protocol import schema,transport
from jsonschema.exceptions import ValidationError

ROLES=('manager-strategic','coordinator-plan','narrow','narrow','coordinator-review','final')
SCOPES=('L1','L2','L3-A','L3-B','L2','L1')
PROMPTS={
 'manager-strategic':'Write your own best initial answer to the entire objective, then delegate objective-wide investigation in assignment. Include all material alternatives, constraints and uncertainties in the delegated scope. Do not give expected answers, calculations or predictions in the assignment. Draft is for comparison, not specialist context.',
 'coordinator-plan':'Decompose the full objective into exactly two complementary independent investigations. Together cover all material alternatives, constraints and uncertainties. Each question must seek derivations, evidence and possible counterexamples, not supply answers or predicted results. Select sufficient source IDs for each. Do not assume the manager assignment is exhaustive; repair omissions by widening scope.',
 'narrow':'Independently investigate the assigned question from supplied sources only. Show checkable derivations, compare relevant alternatives, distinguish confirmed facts from assumptions, and identify uncertainty. Report findings even if unfavorable. State limitations and actual source IDs used; no fabricated evidence.',
 'coordinator-review':'Critically appraise both original findings against the complete objective and sources. Check arithmetic, threshold comparisons, counterexamples, uncertainty and omitted alternatives. Identify what is supported, what is wrong, and why; independently derive missing material findings where possible. A negative option result is not an inadequate investigation. All findings are unverified; disagreement or rejecting both is allowed. State limitations and basis IDs. Do not request another call.',
 'final':'Author the best complete answer to the original objective, independently checking the initial draft, both original unverified findings and the unverified appraisal. Correct mistakes from any layer, fill gaps using sources, reconcile disagreement, show derivations and material uncertainties. Do not accept claims merely because a specialist or reviewer asserted them. State limitations and actual basis IDs. Your answer is the final deliverable, not a discussion of protocol.'}

class Engine:
    def __init__(self,a,d,rt,task):
        self.a,self.d,self.rt,self.task=a,Path(d),rt,task
        require(a.mode==['fixed-3l'] and a.max_calls==6 and a.max_tools==a.revisions==a.feedback_rounds==0 and a.breadth==1 and a.leaves==2,'unregistered topology')
        require(a.context==32768 and a.generation_budget==12288 and a.max_wire==250000 and all(v['think'] is False and v['model']=='qwen3.5:9b' and v['context']==a.context for v in a.roles.values()),'unregistered settings')
        require(len(task.deliverables)==1,'single deliverable only')
        self.sources={f'S{i+1}':dict(id=f'S{i+1}',logical_name=k,sha256=digest(v.encode()),content=v) for i,(k,v) in enumerate(task.references)}
        require(self.sources,'source inventory required'); self.spent=0; self.rows=[]; self.draft=None; self.final=None
        self.d.mkdir(exist_ok=True); require(not (self.d/'dev5-start.json').exists(),'no resume/overwrite')
        save(self.d/'dev5-start.json',dict(contract='gvs5h-dev5-minimal-v1',task=task.public(),source_inventory=self.sources,settings=vars(a)))
    def ask(self,index,context,ids):
        role=ROLES[index]; scope=SCOPES[index]; call=index+1; require(self.rt.calls==index,'call identity mismatch')
        cfg=self.a.roles[role]; cap=cfg['tokens']; reserve=ROLES[index+1:]; reserved=sum(self.a.roles[r]['tokens'] for r in reserve)
        if self.spent+cap+reserved>self.a.generation_budget: raise BudgetStop('generation reserve')
        self.rt.reserve_final_calls=len(reserve); self.rt.reserve_final_wire=sum(min(12000,self.a.roles[r]['context']) for r in reserve); self.rt.reserve_final_seconds=sum(min(self.a.timeout,max(1,self.a.run_seconds//12)) for r in reserve)
        shape=schema(role,ids); context=deepcopy(context)
        p=dict(model=cfg['model'],stream=False,keep_alive=-1,think=False,format=shape,options=dict(num_ctx=cfg['context'],num_predict=cap,temperature=0),messages=[dict(role='system',content='Use only supplied records and your own intellectual reasoning. No tools. Return exactly the specified JSON fields. '+PROMPTS[role]),dict(role='user',content=canonical(context).decode())])
        folder=self.d/f'dev5-call-{call:04d}'; used=sum(f.stat().st_size for f in self.d.glob('dev5-call-*/*') if f.is_file())
        if used+len(canonical(p))*4+4096>=8*1024*1024:raise BudgetStop('audit storage reserve before dispatch')
        folder.mkdir(mode=0o700)
        save(folder/'context.json',dict(call=call,scope=scope,role=role,allowed_refs=list(ids),context=context,context_sha256=digest(canonical(context))))
        save(folder/'request.json',p)
        try: r=self.rt.request(p,role)
        except BaseException:
            if self.rt.calls>index:self.spent+=cap
            raise
        require(self.rt.calls==call,'unexpected physical call identity')
        count=r.get('eval_count'); self.spent+=count if type(count) is int and 0<=count<=cap else cap
        response_size=len(json.dumps(r,ensure_ascii=False,indent=2,allow_nan=False).encode())
        if used+len(canonical(p))*4+response_size*4+4096>=8*1024*1024:
            save(folder/'audit-budget-stop.json',dict(call=call,response_canonical_sha256=digest(canonical(r)),transport_record=f'calls/{call:04d}.json',note='full response retained by Runtime; broker duplication refused'))
            raise BudgetStop('audit storage reserve after response')
        save(folder/'response.json',r)
        raw=r.get('message',{}).get('content')
        if isinstance(raw,str): atomic(folder/'raw.txt',raw)
        if type(count) is int and count>cap: raise Stop('provider generation cap exceeded')
        row=dict(call=call,scope=scope,role=role,input_tokens=r.get('prompt_eval_count'),output_tokens=count,request_bytes=len(canonical(p)),schema_bytes=len(canonical(shape)),raw_sha256=digest(raw.encode()) if isinstance(raw,str) else None)
        try:
            v=transport(r,shape)
        except (ValueError,KeyError,TypeError,ValidationError) as e:
            save(folder/'diagnostic.json',dict(error=str(e)[:4000])); row['transport']='NACK'; v=None
        else:
            row.update(transport='ACK',normalized_sha256=digest(canonical(v)))
            atomic(folder/'normalized.json',canonical(v).decode())
        # ACK/NACK is the only status sent downstream. No diagnostic coaching.
        save(folder/'ack.json',dict(call=call,scope=scope,status=row['transport'])); self.rows.append(row); save(self.d/'transport-ledger.json',self.rows)
        return v
    def execute(self):
        task=dict(objective=self.task.objective,constraints=list(self.task.constraints),deliverables=list(self.task.deliverables)); src=list(self.sources.values()); ids=list(self.sources)
        plan=self.ask(0,dict(task=task,sources=src),ids)
        if plan is None:return
        self.draft=plan['draft']; atomic(self.d/'initial-draft.txt',self.draft)
        split=self.ask(1,dict(task=task,sources=src,assignment=plan['assignment']),ids)
        if split is None:return
        findings=[]
        for i,key in enumerate(('first','second')):
            assignment=split[key]; selected=assignment['sources']; fid=('F1','F2')[i]
            v=self.ask(2+i,dict(question=assignment['question'],constraints=list(self.task.constraints),sources=[self.sources[k] for k in selected]),selected)
            findings.append(dict(id=fid,assignment=assignment,status='ACK' if v is not None else 'NACK',unverified=v))
        valid_ids=[f['id'] for f in findings if f['status']=='ACK']; review=self.ask(4,dict(task=task,sources=src,findings=findings),ids+valid_ids)
        self.final=self.ask(5,dict(task=task,sources=src,initial_draft=self.draft,findings=findings,appraisal=dict(id='R1',status='ACK' if review is not None else 'NACK',unverified=review)),ids+valid_ids+(['R1'] if review is not None else []))
    def run(self):
        """One execution and one cleanup; deliver only after verified cleanup."""
        require(not (self.d/'result.json').exists() and not self.rows,'no second attempt')
        error=None; cleanup=False
        try:self.execute()
        except (Exception,KeyboardInterrupt) as e:error=str(e) or type(e).__name__
        finally:
            try:cleanup=self.rt.close() is True
            except (Exception,KeyboardInterrupt) as e:error=(error+'; ' if error else '')+'cleanup: '+(str(e) or type(e).__name__)
        clean=bool(cleanup and not self.rt.uncertain and not self.rt.stopped and error is None and not self.rt.lease.marker.exists())
        complete=clean and len(self.rows)==6 and all(r['transport']=='ACK' for r in self.rows)
        # Never mark intellectual acceptance, promotion or quality automatically.
        delivery='none'; body=None
        if clean and self.final is not None: delivery='authored-final-unverified'; body=self.final['answer']
        elif clean and self.draft is not None: delivery='initial-draft-recovery-only'; body=self.draft
        if body is not None:
            path=self.d/'delivery'; path.mkdir(mode=0o700); atomic(path/self.task.deliverables[0],body)
        result=dict(contract='gvs5h-dev5-minimal-v1',physical_calls=self.rt.calls,wire_reservations=self.rt.wire,generation_charged=self.spent,transport=self.rows,protocol_complete=complete,operational_success=clean,cleanup_verified=cleanup,uncertainty_marker_present=self.rt.lease.marker.exists(),error=error,delivery=delivery,delivery_sha256=digest(body.encode()) if body is not None else None,final_limitations=self.final['limitations'] if self.final is not None else None,intellectual_acceptance=None,promotion=None,intelligence_improvement=None)
        save(self.d/'result.json',result); return result
