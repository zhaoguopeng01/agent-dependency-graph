"""Post-hoc deterministic diagnostic. Never sends a packet or creates a new history."""
from t3_run import *
import hashlib,copy
from unittest.mock import patch

def check():
    p=RUN/'T3/G3'
    r=g.read(p/'result.json')
    b=build(3)
    prev=g.read(V2/'runs/T2/G3/result.json')['state']
    req=json.loads(g.read(p/'maintain/request.json')['messages'][0]['content'].splitlines()[-1])
    ds={x['id']:x for x in r['state']['archive']}
    d,f='3D24a','3F24'
    assert ds[d] in req['新增'] and ds[f] not in req['前期原件']+req['新增']
    dm,fm=[b['meta'][x] for x in [d,f]]
    assert dm['src']==fm['src']==f and dm['tag']==fm['tag']=='5.1' and dm['loc']==fm['loc']
    disk=ROOT/'sources/T3'/fm['loc']
    raw=disk.read_bytes()
    marker=b'L1-139\n'
    assert len(raw.splitlines())==139 and marker+raw==ds[d]['text'].encode() and raw==ds[f]['text'].encode()
    assert r['issue']=='over_packet' and not r['answer'] and not r['state']['events'][-1]['items']
    out=dict(path=fm['loc'],tag=fm['tag'],file=f,view=d,span=[1,139],source_sha256=sha(disk),
        digest_view_without_header=hashlib.sha256(ds[d]['text'].encode()[len(marker):]).hexdigest(),
        bytes=len(raw),limit=PACK,actual_delivered=False,diagnostic_only=True,steps={})
    for key,packet in [('first_selection',r['initial_packet']),('reselection',r['state']['packet'])]:
        answer=r[key]
        assert g.fmt(answer).count(f)==1
        hit,=[x for x in answer['items'] if f in v.reference(x)]
        assert hit['key']=='02' and [f] in hit['evidence']
        ids=sorted(set().union(*(v.reference(x)for x in answer['items'])))
        assert set(ids)-{x['id'] for x in req['前期原件']+req['新增']}=={f}
        changed=copy.deepcopy(answer)
        j=changed['items'][answer['items'].index(hit)]['evidence']
        j[j.index([f])]=[d]
        def replay(choice):
            return native('G3',b,prev,lambda *args:copy.deepcopy(choice))
        actual=replay(answer)
        alt=replay(changed)
        assert actual['packet']==packet and actual['unknown']==[f] and len(packet['docs'])==len(ds)
        assert not alt['unknown'] and not alt.get('fallback') and cost(alt['packet'])<=PACK<cost(packet)
        assert set(measure(alt['packet'])['ids'])<=set(ids)-{f}|{d}
        out['steps'][key]=dict(items=len(answer['items']),trigger=hit,intended_ids=ids,
            intended_docs_only=count(dict(note='',docs=[x for x in ds.values() if x['id'] in ids])),
            actual_docs=len(packet['docs']),actual_tokens=cost(packet),actual_fallback=actual['fallback'],
            offline_substitution=measure(alt['packet']))
    return out

if __name__=='__main__':
    assert __debug__
    with patch.object(g.bridge.gpt_api,'complete',side_effect=AssertionError('offline only')):
        out=check()
    stable(ROOT/'identity.json',out,'--build' in sys.argv)
    print([(k,v['actual_tokens'],v['offline_substitution']['tokens']) for k,v in out['steps'].items()])
