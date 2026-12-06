"""Read-only DEV5 custody check, not semantic evaluation or independent attestation."""
import argparse,json
from pathlib import Path
from contracts import strict_json,require,digest
from stage2210.broker_core import canonical
from .protocol import transport,schema
from .engine import ROLES,SCOPES
from jsonschema.exceptions import ValidationError

def read(p):return strict_json(p.read_text())
def inspect(root):
    root=Path(root); result=read(root/'result.json'); start=read(root/'dev5-start.json'); rows=result['transport']; physical=result['physical_calls']
    require(0<=len(rows)<=physical<=6,'call sequence bounds'); require(rows==read(root/'transport-ledger.json') if rows else not (root/'transport-ledger.json').exists(),'ledger mismatch')
    require(result['intellectual_acceptance'] is result['promotion'] is result['intelligence_improvement'] is None,'unexpected intellectual credit')
    src=start['source_inventory']; require(all(k==v['id'] and digest(v['content'].encode())==v['sha256'] for k,v in src.items()),'source identity mismatch')
    expected_sources=[dict(logical_name=r['id'],sha256=r['sha256'],content=r['content']) for r in start['task']['references']]
    require([{k:v[k] for k in ('logical_name','sha256','content')} for v in src.values()]==expected_sources,'task/source mismatch')
    normalized=[]; raw_checked=0
    for i,row in enumerate(rows):
        call=i+1; d=root/f'dev5-call-{call:04d}'; ctx=read(d/'context.json'); p=read(d/'request.json'); r=read(d/'response.json')
        require(row['call']==ctx['call']==call and row['role']==ctx['role']==ROLES[i] and row['scope']==ctx['scope']==SCOPES[i],'call identity mismatch')
        require(digest(canonical(ctx['context']))==ctx['context_sha256'] and p['messages'][1]['content']==canonical(ctx['context']).decode(),'context/request mismatch')
        require(p['think'] is False and 'tools' not in p and p['format']==schema(ROLES[i],ctx['allowed_refs']),'request shape/effort mismatch')
        require(len(canonical(p))==row['request_bytes'] and len(canonical(p['format']))==row['schema_bytes'],'request accounting mismatch')
        # Actual Runtime archives the transport request/response as well; scripted seam has no calls directory.
        record=root/'calls'/f'{call:04d}.json'
        if (root/'calls').exists():
            rr=read(record); require(rr['request']==p and rr['response']==r and rr['status']=='returned','Runtime/broker mismatch')
        raw=r.get('message',{}).get('content')
        if isinstance(raw,str):
            require((d/'raw.txt').read_bytes()==raw.encode() and digest(raw.encode())==row['raw_sha256'],'raw text mismatch');raw_checked+=1
        try:v=transport(r,p['format'])
        except (ValueError,KeyError,TypeError,ValidationError):v=None
        ack='ACK' if v is not None else 'NACK';require(row['transport']==ack and read(d/'ack.json')==dict(call=call,scope=SCOPES[i],status=ack),'transport mismatch')
        if v is not None:require((d/'normalized.json').read_bytes()==canonical(v) and digest(canonical(v))==row['normalized_sha256'],'normalization mismatch')
        else:require(not (d/'normalized.json').exists(),'NACK has normalized content')
        normalized.append(v)
    # Check actual routes, not the truth of model claims.
    def context(i):return read(root/f'dev5-call-{i+1:04d}'/'context.json')['context']
    for i in (0,1,4,5):
        if i<len(rows):require(context(i)['sources']==list(src.values()),'full source routing mismatch')
    if len(rows)>=2:require(context(1)['assignment']==normalized[0]['assignment'] and set(context(1))=={'task','sources','assignment'},'L2 planning context mismatch')
    for i,k in ((2,'first'),(3,'second')):
        if i<len(rows):
            ass=normalized[1][k]; c=context(i); require(c['question']==ass['question'] and c['sources']==[src[s] for s in ass['sources']] and set(c)=={'question','constraints','sources'},'independent leaf routing mismatch')
    if len(rows)>=5:
        expected=[dict(id=f'F{i+1}',assignment=normalized[1][k],status='ACK' if normalized[i+2] is not None else 'NACK',unverified=normalized[i+2]) for i,k in enumerate(('first','second'))]
        require(context(4)['findings']==expected,'review findings routing mismatch')
        if len(rows)==6:require(context(5)['findings']==expected and context(5)['initial_draft']==normalized[0]['draft'] and context(5)['appraisal']==dict(id='R1',status='ACK' if normalized[4] is not None else 'NACK',unverified=normalized[4]),'final context mismatch')
    clean=result['operational_success']; require(not clean or (result['cleanup_verified'] is True and not result['uncertainty_marker_present'] and result['error'] is None),'operational disposition mismatch')
    require(result['protocol_complete']==(clean and len(rows)==6 and all(v is not None for v in normalized)),'completion mismatch')
    expected='none'; body=None
    if clean and len(normalized)==6 and normalized[5] is not None:expected='authored-final-unverified';body=normalized[5]['answer']
    elif clean and normalized and normalized[0] is not None:expected='initial-draft-recovery-only';body=normalized[0]['draft']
    require(result['delivery']==expected,'delivery status mismatch')
    if body is not None:
        p=root/'delivery'/start['task']['deliverables'][0];require(p.read_bytes()==body.encode() and result['delivery_sha256']==digest(body.encode()),'delivery bytes mismatch')
    else:require(not (root/'delivery').exists() and result['delivery_sha256'] is None,'unexpected delivery')
    return dict(status='PASS',physical_calls=physical,transport_rows=len(rows),raw_checked=raw_checked,delivery=expected,classification='local structural custody check, not independent or intellectual qualification')

def main():
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args();print(json.dumps(inspect(a.run),indent=2))
if __name__=='__main__':main()
