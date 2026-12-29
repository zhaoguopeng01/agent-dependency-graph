import json, hashlib,re
from collections import Counter
from time import process_time_ns as cpu,perf_counter_ns as wall
from statistics import median
from adapt_lvk import Maps,OLD,old
from core import digest

def clean(x):
    return re.sub(r'\s+','',str(x))

def run(gate):
    model=Maps(shared=True)
    raw=old.SOURCE.read_bytes()
    docs=json.loads(raw)
    snapshots={}
    log=[]
    for d in docs:
        if d['utc']>=old.GATES[gate]:break
        for rec,step in model.ingest(d):
            t=model.tables()
            snapshots[rec['id']]=t
            log.append(dict(source=rec['id'],**step))
    reference=json.loads((OLD/'audit/gw/gold.json').read_bytes())
    assert reference['source_sha256']==hashlib.sha256(raw).hexdigest()
    sealed=json.loads((old.ROOT/(gate+'.json')).read_bytes())
    assert model.events==sealed['events']
    assert len(log)==len(snapshots)
    final=model.tables()
    reports={k:v for k,v in reference['reports'].items() if v['utc']<old.GATES[gate]}
    assert set(final['history'])==set(reports)
    for base in ('event','reverse'):
        prev=sealed[base]
        for rec in prev['log']:
            t=snapshots[rec['trigger']]
            assert t['current']==rec['asof'] and t['review']==rec['review']
        assert all(final[k]==prev['delivery'][k] for k in final)
    before=Counter()
    checks=[]
    for doc,r in reports.items():
        initial=None
        for f in ('event','utc','map','version','coverage'):
            assert clean(final['history'][doc][f])==clean(r[f])
        for event in r['trace']:
            sid=event['id']
            if sid not in snapshots:
                assert sid in {m['id'] for m in r['maps'] if m['utc']>=old.GATES[gate]}
                continue
            t=snapshots[sid]
            assert t['history'][doc]==final['history'][doc]
            assert (doc in t['current'])==event['match'] and (doc in t['review'])!=event['match']
            pos=(t['current']|t['review'])[doc]
            assert pos['official']==event['official']
            v=next((m['version'] for m in r['maps'] if m['id']==event['official']),None)
            assert pos['version_alert']==(event['match'] and None not in (r['version'],v) and r['version']!=v)
            kind='initial' if initial is None else ('change' if initial!=event['match'] else 'keep')
            before[kind]+=1
            initial=event['match']
            checks.append(dict(report=doc,trigger=sid,kind=kind,matched=initial,**pos))
        assert not model.net.read_for((doc,'routing'),'measurement')
    if gate=='all':
        assert before==dict(initial=21,change=3,keep=1) and final['history']['36687']['version']=='2'
        assert all(not r['matched'] for r in checks if r['kind']!='initial')
        baseline=json.loads((old.ROOT/'dev.json').read_bytes())
        assert model.events[:len(baseline['events'])]==baseline['events']
    assert model.net.links_at(len(model.net.trace))==dict(model.net.links)
    assert model.tables(legacy=True)==final
    print(gate,len(log),before,len(final['current']),len(final['review']))
    return dict(gate=gate,counts=dict(before),receipts=log,inspected=checks,final=final)

def benchmark(n=9):
    # Exclude the unrelated E projection for *all* contenders. Check equal delivered bytes.
    samples={k:[] for k in ('G4','event','reverse')}
    for i in range(n+1):
        order=list(samples)
        outputs=set()
        for arm in order[i%3:]+order[:i%3]:
            a=cpu();w=wall()
            raw=old.SOURCE.read_bytes()
            _,events=old.parse(raw,'all')
            if arm=='G4':
                m=Maps()
                for e in events:m.step(e)
                payload=m.tables()
            else:
                m,_=old.replay(events,arm)
                payload=m.payload()
                del payload['official']
            data=old.encoded(payload)
            elapsed=[(cpu()-a)/1e6,(wall()-w)/1e6]
            outputs.add(data)
            if i:samples[arm].append(elapsed)
        assert len(outputs)==1
    return dict(medians={k:[round(median(x),3) for x in zip(*v)] for k,v in samples.items()},samples=samples)
