from contracts import fields,require,text,strings
import re
NODE_FIELDS='assignment deliverable entity constraints dependencies required rationale resources repeat_reason'
def plan(raw,allowed,minimum,maximum,prefix='T'):
    require(type(raw) is list and minimum<=len(raw)<=maximum,'plan breadth out of bounds')
    nodes={}; seen=set()
    for idx,n in enumerate(raw,1):
        fields(n,NODE_FIELDS); a=text(n['assignment'],3000); text(n['deliverable'],1000); text(n['entity'],1000); text(n['rationale'],1000)
        require(not re.fullmatch(r'(?i)(?:task|leaf|node|[TL])?\s*\d+',a.strip()),'placeholder assignment'); strings(n['constraints']); strings(n['resources']); require(set(n['resources'])<=set(allowed),'unknown resource'); require(type(n['required']) is bool,'required must be boolean'); require(type(n['repeat_reason']) is str,'repeat_reason must be text')
        key=tuple(' '.join(str(v).casefold().split()) for v in (a,n['deliverable'],n['entity'],n['constraints']))
        require(key not in seen or n['repeat_reason'].strip(),'exact duplicate without rationale'); seen.add(key)
        deps=n['dependencies']; require(type(deps) is list and all(type(i) is int and 1<=i<=len(raw) and i!=idx for i in deps) and len(set(deps))==len(deps),'invalid dependency indexes')
        i=f'{prefix}{idx}'; nodes[i]={**n,'dependencies':[f'{prefix}{j}' for j in deps],'state':'proposed','id':i}
    pending=set(nodes); done=set()
    while pending:
        ready={i for i in pending if set(nodes[i]['dependencies'])<=done}; require(bool(ready),'cyclic dependencies'); pending-=ready; done|=ready
    return nodes
