"""DEV5 intellectual wire contract. Transport ACK is not acceptance."""
from contracts import strict_json, require, digest
from stage2210.broker_core import canonical
from jsonschema import Draft202012Validator

S={'type':'string','minLength':1,'maxLength':64000}
LIMITS={'type':'array','items':S,'maxItems':16}
def obj(**props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def refs(ids,minimum=0):
    ids=list(ids)
    return {'type':'array','items':{'type':'string','enum':ids} if ids else {'type':'string'},'uniqueItems':True,'minItems':minimum,'maxItems':len(ids)}
def schema(role,ids):
    assignment=obj(question=S,sources=refs(ids,1))
    if role=='manager-strategic': return obj(draft=S,assignment=S)
    if role=='coordinator-plan': return obj(first=assignment,second=assignment)
    if role=='narrow': return obj(findings=S,limitations=LIMITS,basis=refs(ids))
    if role=='coordinator-review': return obj(assessment=S,limitations=LIMITS,basis=refs(ids))
    if role=='final': return obj(answer=S,limitations=LIMITS,basis=refs(ids))
    raise ValueError('unknown role')

def normalize(raw,shape):
    require(type(raw) is str,'non-text content')
    require(len(raw.encode('utf-8'))<=256*1024,'authored output storage cap')
    value=strict_json(raw)
    Draft202012Validator(shape).validate(value)
    def inspect(v):
        if isinstance(v,str): require(bool(v.strip()),'blank authored text'); v.encode('utf-8')
        elif isinstance(v,dict):
            for item in v.values(): inspect(item)
        elif isinstance(v,list):
            for item in v: inspect(item)
    inspect(value)
    return value

def transport(response,shape):
    require(response.get('done') is True and response.get('done_reason')=='stop','nonterminal/truncated response')
    m=response['message']; require(m.get('role')=='assistant','wrong message role')
    require(not m.get('tool_calls') and not m.get('thinking'),'tool or thinking content refused')
    return normalize(m['content'],shape)

def historical_review(raw,context):
    """Explicit archival adapter; NOT the live DEV5 review schema or a promotion.
    Resolve no old decision into a new decision. Preserve the complete authored object.
    """
    d=context['context']; aliases=context['aliases']; allowed=set(aliases)
    source_aliases=[k for k,v in aliases.items() if v in d['sources']]
    app={k:obj(disposition={'enum':['used','reconciled','rejected','partial']},refs=refs([a for a,v in aliases.items() if v in child['current_refs']]),reason=S) for k,child in d['children'].items()}
    shape=obj(decision={'enum':['synthesize','critique']},body=S,basis=refs(source_aliases),appraisals=obj(**app))
    # Historical F1 challenge is preserved, never executed.
    if 'rework' in strict_json(raw):
        shape['properties']['rework']=obj(target={'enum':list(app)},request=S); shape['required'].append('rework')
    if 'issues' in strict_json(raw):
        shape['properties']['issues']={'type':'array','items':obj(operation={'enum':['resolve']},issue={'enum':list(d['issues'])},kind={'enum':['contradiction','external','verification']},reason=S),'maxItems':12}
        shape['required'].append('issues')
    v=normalize(raw,shape)
    return dict(contract='dev4-historical-review-archive',raw_sha256=digest(raw.encode()),authored=v,aliases=aliases,transport='ACK',historical_rejection_unchanged=True,promoted=False,executed_rework=False)
