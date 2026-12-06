"""Strict public input and model output contracts. No examiner data accepted."""
import hashlib, json, re
from dataclasses import dataclass

def digest(b): return hashlib.sha256(b).hexdigest()
def require(ok, message):
    if not ok: raise ValueError(message)
def strict_json(s):
    def pairs(items):
        d={}
        for k,v in items:
            require(k not in d, 'duplicate JSON key: '+k); d[k]=v
        return d
    def bad(x): raise ValueError('nonfinite JSON: '+x)
    return json.loads(s,object_pairs_hook=pairs,parse_constant=bad)
def fields(x, keys): require(type(x) is dict and set(x)==set(keys.split()), 'expected fields: '+keys)
def text(x, limit=100000):
    require(type(x) is str and bool(x.strip()) and len(x.encode('utf-8'))<=limit,'nonempty bounded UTF-8 text required'); return x
def strings(x):
    require(type(x) is list and all(type(v) is str for v in x), 'expected string list'); return x
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z')
def name(x):
    require(type(x) is str and NAME.fullmatch(x) and x not in ('.','..'),'invalid logical name'); return x
@dataclass(frozen=True)
class Task:
    id:str; objective:str; constraints:tuple; references:tuple; deliverables:tuple
    @classmethod
    def load(cls,x):
        fields(x,'id objective constraints references deliverables')
        name(x['id']); text(x['objective'],64000); strings(x['constraints']); strings(x['deliverables'])
        require(len(set(x['deliverables']))==len(x['deliverables'])<=16,'duplicate/excess deliverables')
        for n in x['deliverables']: name(n)
        require(type(x['references']) is list and len(x['references'])<=16,'invalid references')
        refs=[]
        for r in x['references']:
            fields(r,'id content'); refs.append((name(r['id']),text(r['content'],64000)))
        require(len({r[0] for r in refs})==len(refs),'duplicate reference IDs')
        return cls(x['id'],x['objective'],tuple(x['constraints']),tuple(refs),tuple(x['deliverables']))
    def public(self):
        return dict(id=self.id,objective=self.objective,objective_sha256=digest(self.objective.encode()),constraints=list(self.constraints),references=[dict(id=k,content=v,sha256=digest(v.encode())) for k,v in self.references],deliverables=list(self.deliverables),tools='disabled')

    def model_facing(self):
        # Preserve integrity metadata in the ledger/preregistration, not task instructions.
        return dict(id=self.id,objective=self.objective,constraints=list(self.constraints),references=[dict(id=k,content=v) for k,v in self.references],deliverables=list(self.deliverables),tools='disabled')

def candidate(x):
    fields(x,'answer artifacts limitations complete')
    require(type(x['answer']) is str,'answer must be text'); strings(x['limitations']); require(type(x['complete']) is bool,'complete must be boolean')
    require(type(x['artifacts']) is list and len(x['artifacts'])<=16,'invalid artifacts')
    names=set()
    for a in x['artifacts']:
        fields(a,'name media_type content'); n=name(a['name']); require(n not in names,'duplicate artifact name'); names.add(n); text(a['media_type'],100); require(type(a['content']) is str,'artifact content must be text')
    require(x['answer'].strip() or x['artifacts'],'empty candidate'); return x
