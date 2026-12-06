"""Role-specific native Ollama JSON Schema; semantic validation remains authoritative.

No task answers, private criteria or examples are embedded here. Use a conservative
subset of JSON Schema; unsupported provider constraints are not grounds for fallback.
"""
from contracts import require

S={'type':'string'}
B={'type':'boolean'}
I={'type':'integer'}
def obj(**props):
    return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def array(items,lo=None,hi=None):
    return {'type':'array','items':items,**({'minItems':lo} if lo is not None else {}),**({'maxItems':hi} if hi is not None else {})}
def enum(values):
    values=list(values)
    require(bool(values),'empty enum')
    return {'type':'string','enum':values}
def strings(): return array(S)
def allowed_ids(ids): return array(enum(ids)) if ids else array(S,0,0)
def candidate_schema():
    return obj(answer=S,artifacts=array(obj(name=S,media_type=S,content=S),0,16),limitations=strings(),complete=B)
def node_schema(resources):
    return obj(assignment=S,deliverable=S,entity=S,constraints=strings(),dependencies=array(I),required=B,rationale=S,resources=allowed_ids(resources),repeat_reason=S)
def plan_schema(resources,lo,hi,route=False):
    node=node_schema(resources)
    draft={'anyOf':[candidate_schema(),{'type':'null'}]}
    if route:
        # The semantic validator enforces route-dependent node/draft requirements.
        return obj(route=enum(['direct','2l','3l']),rationale=S,nodes=array(node,0,hi),draft=draft)
    return obj(nodes=array(node,lo,hi),draft=draft)
def replacement_schema(resources,bad):
    return obj(replace=enum(bad),rationale=S,node=node_schema(resources))
def review_schema(ids,final=False,branches=()):
    disp=obj(id=enum(ids) if ids else S,decision=enum(['supports','contradicts','irrelevant','invalid','unresolved']),rationale=S)
    props=dict(candidate=candidate_schema(),dispositions=array(disp,len(ids),len(ids)))
    if not final: props['accept']=B
    if branches:
        props['branch_decisions']=array(obj(id=enum(branches),accept=B,rationale=S,contribution=allowed_ids(ids)),len(branches),len(branches))
    return obj(**props)
