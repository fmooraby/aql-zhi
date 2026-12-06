"""Stage A deterministic contract boundary. No I/O, scheduling or reasoning.
Canonical proposals are immutable bytes; identities are host supplied, never credit.
"""
from dataclasses import dataclass
import json
from contracts import strict_json, require, fields, strings, text, digest, name
from planner import plan as legacy_plan
from schemas import obj, array, enum, S, B

CONTRACT='v2210-stage-a-dev4-intellectual-p3-r1'
CLOSED=('used','reconciled')
DISPOSITIONS=(*CLOSED,'partial','rejected','unresolved')
NULL={'type':'null'}
def nullable(s): return {'anyOf':[s,NULL]}
def canonical(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
def parse(raw):
    require(type(raw) is bytes,'expected raw UTF-8 bytes')
    require(0<len(raw)<=512000,'empty or oversized response')
    x=strict_json(raw.decode('utf-8','strict'))
    # Reject exponent overflow and escaped lone surrogates too.
    canonical(x)
    return x

def refs(x,allowed,minimum=0):
    strings(x); require(minimum<=len(x)<=32 and len(x)==len(set(x)) and set(x)<=set(allowed),'duplicate, unknown or missing explicit reference'); return x

def short(s,cap=800,empty=False):
    require(type(s) is str and (empty or s.strip()) and len(s.encode('utf-8'))<=cap,'invalid bounded text'); return s

def texts(x,cap=800):
    strings(x); require(len(x)<=16,'too many text entries'); return [short(s,cap) for s in x]

def issue_id(kind,text): return 'I'+digest(canonical([kind,text]))[:16]

def scoped_issue(row, allowed, base):
    """Missing targets is scope-wide; explicit targets are nonempty owned slots."""
    fields(row,base+(' targets' if 'targets' in row else ''))
    if 'targets' in row: refs(row['targets'],allowed,1)

def issue_targets(row, required):
    return set(row.get('targets',required))

def optional_obj(required, **optional):
    # JSON Schema optional keys; cross-field operation restrictions remain in validate.
    return {**obj(**required,**optional),'required':list(required)}

def ref_schema(ids): return array(enum(ids),0,min(32,len(ids))) if ids else array(S,0,0)

@dataclass(frozen=True)
class Proposal:
    contract:str
    revision:int
    call:int
    scope:str
    role:str
    raw_sha256:str
    context_sha256:str
    payload:bytes
    @property
    def id(self): return digest(canonical([self.contract,self.revision,self.call,self.scope,self.role,self.raw_sha256,self.context_sha256,digest(self.payload)]))
    def value(self): return parse(self.payload)

@dataclass(frozen=True)
class Context:
    revision:int
    call:int
    scope:str
    role:str
    data:bytes
    @classmethod
    def make(cls,revision,call,scope,role,data): return cls(revision,call,scope,role,canonical(data))
    def value(self): return parse(self.data)
    def aliases(self):
        # Scoped, revision/call-specific names prevent stale alias use.
        return {f'c{self.call}e{i+1}':e['id'] for i,e in enumerate(self.value()['evidence'])}
    def public(self):
        d=self.value(); aliases={v:k for k,v in self.aliases().items()}
        d['evidence']=[{**{k:v for k,v in e.items() if k!='id'},'ref':aliases[e['id']]} for e in d['evidence']]
        d['sources']=[aliases[e] for e in d['sources']]
        if 'upstream_products' in d: d['upstream_products']=[aliases[e] for e in d['upstream_products']]
        if d.get('assignment'):
            d['assignment']={**d['assignment'],'source_refs':[aliases[e] for e in d['assignment']['source_refs'] if e in aliases]}
            if 'input_refs' in d['assignment']: d['assignment']['input_refs']=[aliases[e] for e in d['assignment']['input_refs']]
        if 'children' in d:
            d['children']={k:{**v,'refs':[aliases[e] for e in v['refs']],**({'current_refs':[aliases[e] for e in v['current_refs']]} if 'current_refs' in v else {}),**({'admitted_files':[aliases[e] for e in v['admitted_files']]} if 'admitted_files' in v else {}),**({'previous_product':aliases[v['previous_product']], 'previous_appraisal':{**v['previous_appraisal'],'refs':[aliases[e] for e in v['previous_appraisal']['refs']],'basis':[aliases[e] for e in v['previous_appraisal']['basis']]}} if 'previous_product' in v else {})} for k,v in d['children'].items()}
        for child in d.get('children',{}).values():
            if child.get('rework_history'): child['rework_history']['refs']=[aliases[e] for e in child['rework_history']['refs']]
        if 'incumbent' in d and d['incumbent']:
            d['incumbent']={k:v for k,v in d['incumbent'].items() if k not in ('evidence','answer')}
        if d.get('initial_draft_baseline'): d['initial_draft_baseline']['refs']=[aliases[e] for e in d['initial_draft_baseline']['refs']]
        if d.get('rework_request'): d['rework_request']['refs']=[aliases[e] for e in d['rework_request']['refs']]
        return {'contract':CONTRACT,**d}

def feasible(d):
    out=['defer','decline','replace']
    inc=d.get('incumbent')
    if inc:
        out.append('retain')
        if not d['pending'] and set(d['required_files'])<=set(inc['files']) and set(d['required'])==set(d['children']) and all(v['adequate'] for v in d['children'].values()): out.append('certify')
    return out

def schema(ctx):
    d=ctx.value(); a=list(ctx.aliases()); reverse={v:k for k,v in ctx.aliases().items()}
    if ctx.role in ('manager-strategic','coordinator-plan'):
        variants=[]
        for n in range(d['lo'],len(d['slots'])+1):
            slots=d['slots'][:n]; props={}
            for k in slots:
                other=[x for x in slots if x!=k]
                p=obj(question=S,work_product=S,entity=S,constraints=array(S),hypotheses=array(S),source_refs=ref_schema([reverse[e] for e in d['sources']]),prerequisites=array(obj(slot=enum(other) if other else S,product=S,reason=S),0,len(other)),rationale=S,repeat_reason=S)
                p['properties']['output_kind']=enum(['finding','text-file']); p['required'].append('output_kind')
                if d.get('upstream_products'):
                    p['properties']['input_refs']=ref_schema([reverse[e] for e in d['upstream_products']]); p['required'].append('input_refs')
                props[k]=p
            issue_props=dict(kind=enum(['external','contradiction','verification']),text=S)
            plan_props=dict(nodes=obj(**props),issues=array(optional_obj(issue_props,targets=array(enum(slots),1,len(slots))),0,12))
            if ctx.role=='manager-strategic':
                allowed=d.get('draft_files',[])
                plan_props['draft']=nullable(obj(answer=S,answer_file=enum(['',*allowed]),artifacts=array(obj(name=enum(allowed) if allowed else S,media_type=S,content=S),0,len(allowed)),limitations=array(S),basis=ref_schema([reverse[e] for e in d['sources']])))
            variants.append(obj(**plan_props))
        return variants[0] if len(variants)==1 else {'anyOf':variants}
    if ctx.role=='narrow': return obj(finding=S,basis=ref_schema(a),limitations=array(S),coverage=B)
    artifacts=[reverse[e['id']] for e in d['evidence'] if e['kind']=='artifact' and e['logical_name'] in d['allowed_files']]
    allowed=d['allowed_files']
    candidate=obj(answer=S,answer_file=enum(['',*allowed]),artifacts=array(obj(name=enum(allowed) if allowed else S,media_type=S,content=S),0,0 if len(allowed)<=1 else len(allowed)),reuse=ref_schema(artifacts),limitations=array(S),complete=B)
    apps=obj(**{k:optional_obj(dict(disposition=enum(DISPOSITIONS),refs=ref_schema([reverse[e] for e in v['refs']]),reason=S,product=nullable(S)),**({'reaffirm':enum([reverse[v['previous_product']]])} if 'previous_product' in v else {})) for k,v in d['children'].items()})
    issue_props=dict(issue=S,kind=enum(['external','contradiction','verification']),reason=S)
    issues=array(optional_obj(dict(operation=enum(['new','conditional','resolve']),**issue_props),targets=array(enum(d['required']),1,len(d['required'])),resolution_refs=ref_schema(a)),0,12)
    props=dict(finding=nullable(S),basis=ref_schema([reverse[e] for e in d['sources']]),appraisals=apps,reason=S,issues=issues)
    # Cross-field action/candidate compatibility is enforced by validate; avoid repeating
    # the entire appraisal schema for every action.
    return obj(action=enum(feasible(d)),candidate=nullable(candidate),**props)

def validate(ctx,raw,done_reason='stop',tool_calls=False):
    require(done_reason=='stop' and not tool_calls,'non-stop/truncated or tool output')
    x=parse(raw); d=ctx.value(); mapping=ctx.aliases(); changes=[]
    require(len(mapping)==len(set(mapping.values())),'ambiguous evidence identity')
    def maprefs(values,allowed,minimum=0,path='refs'):
        refs(values,mapping,minimum); out=[mapping[a] for a in values]; refs(out,allowed,minimum)
        changes.extend(dict(type='explicit-alias',path=path,index=i,alias=a,id=mapping[a],before_sha256=digest(canonical(a)),after_sha256=digest(canonical(mapping[a]))) for i,a in enumerate(values)); return out
    if ctx.role in ('manager-strategic','coordinator-plan'):
        fields(x,'nodes issues draft' if ctx.role=='manager-strategic' else 'nodes issues'); nodes=x['nodes']; require(type(nodes) is dict and d['lo']<=len(nodes)<=len(d['slots']) and set(nodes)==set(d['slots'][:len(nodes)]),'invalid plan slots')
        translated=[]; canonical_nodes={}
        for sid in d['slots'][:len(nodes)]:
            n=nodes[sid]; fields(n,'question work_product entity constraints hypotheses source_refs prerequisites rationale repeat_reason output_kind'+(' input_refs' if d.get('upstream_products') else ''))
            short(n['question'],3000); short(n['work_product'],1000); short(n['entity'],1000); short(n['rationale'],1000); short(n['repeat_reason'],3200,True); texts(n['constraints']); texts(n['hypotheses']); n['source_refs']=maprefs(n['source_refs'],d['sources'],int(bool(d['sources'])),f'nodes.{sid}.source_refs')
            if d.get('upstream_products'): n['input_refs']=maprefs(n['input_refs'],d['upstream_products'],path=f'nodes.{sid}.input_refs')
            require(type(n['prerequisites']) is list and len(n['prerequisites'])<=len(nodes)-1,'invalid prerequisites'); deps=[]
            for p in n['prerequisites']:
                fields(p,'slot product reason'); require(p['slot'] in nodes and p['slot']!=sid and p['slot'] not in deps,'invalid prerequisite slot'); deps.append(p['slot']); short(p['product']); short(p['reason'])
            require(n['output_kind'] in ('finding','text-file'),'invalid output kind')
            if n['output_kind']=='text-file': name(n['work_product'])
            translated.append(dict(assignment=n['question'],deliverable=n['work_product'],entity=n['entity'],constraints=n['constraints'],resources=[],dependencies=[d['slots'].index(k)+1 for k in deps],required=True,rationale=n['rationale'],repeat_reason=n['repeat_reason']))
            canonical_nodes[sid]=n
        legacy_plan(translated,[],d['lo'],len(d['slots']),d['slots'][0][:-1]); x['nodes']=canonical_nodes
        require(type(x['issues']) is list and len(x['issues'])<=12,'invalid plan issues')
        for row in x['issues']:
            scoped_issue(row,nodes,'kind text'); require(row['kind'] in ('external','contradiction','verification'),'invalid issue kind'); short(row['text'])
        if ctx.role=='manager-strategic' and x['draft'] is not None:
            draft=x['draft']; fields(draft,'answer answer_file artifacts limitations basis'); short(draft['answer'],512000); texts(draft['limitations']); draft['basis']=maprefs(draft['basis'],d['sources'],int(bool(d['sources'])),'draft.basis')
            allowed=d.get('draft_files',[]); af=draft['answer_file']; require(type(af) is str and af in ['',*allowed],'unauthorized draft file'); require(type(draft['artifacts']) is list and len(draft['artifacts'])<=len(allowed),'invalid draft artifacts'); require(not af or not draft['artifacts'],'duplicate draft body'); names=[af] if af else []; bodies=[draft['answer']]
            for a in draft['artifacts']:
                fields(a,'name media_type content'); require(a['name'] in allowed,'unauthorized draft artifact'); short(a['media_type'],100); short(a['content'],512000); require(a['content'] not in bodies,'duplicate draft body'); bodies.append(a['content']); names.append(a['name'])
            require(len(names)==len(set(names)),'duplicate draft logical name')
    elif ctx.role=='narrow':
        fields(x,'finding basis limitations coverage'); short(x['finding'],512000 if d['output_kind']=='text-file' else 2400); x['basis']=maprefs(x['basis'],mapping.values(),int(bool(d['sources'])),'basis'); require(not d['sources'] or set(x['basis'])&set(d['sources']),'original source not selected'); texts(x['limitations']); require(type(x['coverage']) is bool,'invalid coverage')
    else:
        fields(x,'action finding basis appraisals candidate reason issues'); require(x['action'] in feasible(d),'infeasible action'); require((x['candidate'] is not None)==(x['action']=='replace'),'candidate/action mismatch'); short(x['reason']);
        if x['finding'] is not None: short(x['finding'],1200 if d['pending'] else 2400)
        x['basis']=maprefs(x['basis'],d['sources'],int(bool(d['sources'])),'basis')
        fields(x['appraisals'],' '.join(d['children'])); accepted=[]
        for k,a in x['appraisals'].items():
            fields(a,'disposition refs reason product'+(' reaffirm' if 'reaffirm' in a else '')); require(a['disposition'] in DISPOSITIONS,'invalid disposition'); short(a['reason']); child=d['children'][k]; owned={e['id'] for e in d['evidence'] if e['owner']==k and e['kind'] in ('claim','artifact')}; a['refs']=maprefs(a['refs'],set(child['refs'])&owned,int(a['disposition']!='unresolved'),f'appraisals.{k}.refs')
            if a['product'] is not None:
                require(a['disposition'] in CLOSED and a['refs'],'product requires explicit used/reconciled appraisal'); short(a['product'],2400)
            if 'reaffirm' in a:
                prior=child.get('previous_product'); require(prior is not None,'no current product to reaffirm')
                a['reaffirm']=maprefs([a['reaffirm']],{prior},1,f'appraisals.{k}.reaffirm')[0]
                old=child['previous_appraisal']; body=next(e['content'] for e in d['evidence'] if e['id']==prior)
                require(a['product']==body and a['disposition']==old['disposition'] and sorted(a['refs'])==old['refs'] and sorted(x['basis'])==old['basis'],'reaffirmation changes material product or evidence')
            if a['disposition'] in CLOSED and child['adequate'] and set(child['refs'])<=set(a['refs']) and set(a['refs'])&set(child.get('current_refs',child['refs'])): accepted.append(k)
        if x['action']=='replace':
            require(any(a['disposition'] in CLOSED and a['refs'] for a in x['appraisals'].values()) or (ctx.role=='final' and x['candidate']['complete'] is False and bool(d['children'])),'replacement requires actual used/reconciled contribution or explicitly provisional final answer')
            c=x['candidate']; fields(c,'answer answer_file artifacts reuse limitations complete'); short(c['answer'],512000 if c['answer_file'] else (1200 if d['pending'] else 2400 if ctx.role=='coordinator-review' else 512000)); require(type(c['complete']) is bool,'invalid completeness'); texts(c['limitations']); allowed=d['allowed_files']; require(type(c['answer_file']) is str and c['answer_file'] in ['',*allowed],'unauthorized file'); require(type(c['artifacts']) is list and len(c['artifacts'])<=len(allowed),'invalid artifacts'); require(not c['answer_file'] or not c['artifacts'],'duplicate file body'); require(len(allowed)>1 or not c['artifacts'],'single file must use answer_file');
            names=[c['answer_file']] if c['answer_file'] else []; bodies=[c['answer']]
            for a in c['artifacts']:
                fields(a,'name media_type content'); require(a['name'] in allowed,'unauthorized artifact'); short(a['media_type'],100); short(a['content'],512000); require(a['content'] not in bodies,'duplicate body'); bodies.append(a['content']); names.append(a['name'])
            artifacts={e['id']:e for e in d['evidence'] if e['kind']=='artifact' and e['logical_name'] in allowed}; c['reuse']=maprefs(c['reuse'],artifacts,path='candidate.reuse'); permitted=set((d.get('incumbent') or {}).get('evidence',[]));
            for k in accepted:
                child=d['children'][k]; permitted.update(set(x['appraisals'][k]['refs'])&set(child.get('current_refs',child['refs']))); permitted.update(child.get('admitted_files',[]))
            require(set(c['reuse'])<=permitted,'reuse requires admitted current file or incumbent'); require(all(artifacts[e]['content'] not in bodies for e in c['reuse']),'duplicate reused body'); require(x['finding'] is None or x['finding'] not in bodies,'duplicate finding/candidate body'); names += [artifacts[e]['logical_name'] for e in c['reuse']]; require(len(names)==len(set(names)),'duplicate logical name');
            require(not d['pending'] or not c['complete'],'early candidate must be provisional'); require(not c['complete'] or set(d['required_files'])<=set(names),'complete candidate lacks required file'); require(not (d['incumbent'] and d['incumbent']['complete'] and not c['complete']),'incomplete replacement of complete incumbent')
        open_work=set(d['required'])-set(accepted)
        require(type(x['issues']) is list and len(x['issues'])<=12,'invalid issue operations'); seen=set(); existing=d['issues']; unresolved=set(existing)
        for row in x['issues']:
            require(type(row) is dict,'invalid issue operation'); op=row.get('operation'); base='operation issue kind reason'
            if op=='new': scoped_issue(row,d['required'],base)
            else: fields(row,base+(' resolution_refs' if op=='resolve' and 'resolution_refs' in row else ''))
            short(row['reason']); short(row['issue']); require(row['kind'] in ('external','contradiction','verification') and row['issue'] not in seen,'invalid or duplicate issue'); seen.add(row['issue']); op=row['operation'];
            if op=='new':
                key=issue_id(row['kind'],row['issue']); require(key not in existing and key not in d.get('conditional_issues',{}),'existing issue'); unresolved.add(key)
            else:
                require(row['issue'] in existing and existing[row['issue']]['kind']==row['kind'],'unknown or mismatched issue')
                if op=='conditional': require(row['kind']=='external','only external unknown may be conditional'); unresolved.discard(row['issue'])
                elif op=='resolve':
                    targets=issue_targets(existing[row['issue']],d['required']); require(not (targets&open_work) and row['kind']!='external','cannot resolve open verification or establish unknown fact')
                    if 'targets' in existing[row['issue']] or 'resolution_refs' in row:
                        require('resolution_refs' in row,'scoped resolution requires explicit evidence')
                        selected={k:set(x['appraisals'][k]['refs']) for k in targets}; row['resolution_refs']=maprefs(row['resolution_refs'],set().union(*selected.values()),1,'issues.resolution_refs')
                        require(all(set(row['resolution_refs'])&v for v in selected.values()),'resolution evidence missing affected node')
                    unresolved.discard(row['issue'])
                else: raise ValueError('unknown issue operation')
        if x['action']=='certify': require(not open_work and not unresolved,'certification requires all work and issues clear')
    p=Proposal(CONTRACT,ctx.revision,ctx.call,ctx.scope,ctx.role,digest(raw),digest(ctx.data),canonical(x))
    return p,tuple(changes)
