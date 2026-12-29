"""Post hoc elapsed-time diagnostics. Record once on the original Mac.
Uses write timestamps only where both endpoints are in the same live turn.
The per-response audit timer and the dispatcher UTC timestamps remain separate.
"""
from pathlib import Path
from statistics import median
import collections,datetime,hashlib,json,sys
D=Path(__file__).resolve().parent
DST=D/'analysis/local_times.json'
def dt(x):
    return datetime.datetime.fromisoformat(x).timestamp()
def load(p):
    return json.loads(p.read_text())
def sig(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def measure():
    assert __debug__ and not DST.exists()
    seal=D/'sealed/predictions.json';assert seal.exists()
    plan=load(D/'experiment.lock.json')
    records=[]
    for key,arm in plan['schedule']:
        base=D/'runs'/key/arm
        final=load(base/'final.json')
        for j in range(final['turns']):
            p=base/f'turn-{j+1:03d}'
            req=p/'request.json';result=p/'result.json';ob=p/'observation.txt'
            assert ob.exists()==(j+1<final['turns'])
            out=load(result)
            m=out['audit']['elapsed_seconds']
            stamps=[z.stat().st_mtime_ns for z in [req,result,ob] if z.is_file()]
            assert sorted(stamps)==stamps
            r=(stamps[1]-stamps[0])*1e-9
            o=(stamps[2]-stamps[1])*1e-9 if len(stamps)==3 else 0
            assert abs(r-m)<5, (p,r,m)
            records.append(dict(key=key,arm=arm,t=j+1,file_ns=stamps,inference=m,request_to_result=r,tool=o,ops=len(final['trace'][j]['ops']) if ob.exists() else 0))
    dispatch=[]
    for start in sorted((D/'dispatch').glob('*.start.json')):
        end=start.with_name(start.name.replace('.start.','.end.'))
        a,b=load(start),load(end)
        assert a['state']['issued']+b['calls']==b['state']['issued']
        dispatch.append(dict(name=start.name,begin=a['state']['issued'],calls=b['calls'],utc=a['utc'],seconds=dt(b['utc'])-dt(a['utc'])))
    dispatch.sort(key=lambda x:x['begin'])
    cnt=0
    for r in dispatch:
        assert r['begin']==cnt and r['seconds']>0
        cnt+=r['calls']
    assert cnt==len(records)
    payload=dict(origin='original workspace, post hoc estimates',seal_sha256=sig(seal),
        sessions=dispatch,events=records)
    with DST.open('x') as stream:json.dump(payload,stream,indent=1)
def tabulate():
    meta=load(DST)
    assert meta['seal_sha256']==sig(D/'sealed/predictions.json')
    events=meta['events']
    costs=collections.defaultdict(lambda:collections.Counter())
    fam=load(D/'assessment/key.json')
    for row in events:
        stamps=row['file_ns']
        assert abs(row['request_to_result']-(stamps[1]-stamps[0])*1e-9)<1e-6
        assert abs(row['tool']-((stamps[2]-stamps[1])*1e-9 if len(stamps)==3 else 0))<1e-6
        costs[row['key'],row['arm']].update(**{f:row[f]for f in ['inference','tool','request_to_result','ops']})
    detail={}
    for group in ('update','process'):
        detail[group]={}
        for arm in ('initial','small','full','repeat','evidence','fresh'):
            subset=[v for (k,a),v in costs.items() if a==arm and fam[k]['family']==group]
            d=dict(sum(subset,collections.Counter()))
            d.update(n=len(subset),median_m_plus_tool=median(x['inference']+x['tool'] for x in subset),
                 median_tool=median(x['tool'] for x in subset),max_tool=max(x['tool']for x in subset))
            detail[group][arm]=d
    total=sum(costs.values(),collections.Counter())
    total['dispatch']=sum(s['seconds']for s in meta['sessions'])
    total['other_within_dispatch']=total['dispatch']-total['tool']-total['request_to_result']
    assert total['other_within_dispatch']>=0
    detail['totals']=dict(total)
    p=D/'analysis/time_summary.json'
    if p.exists():assert load(p)==detail
    else:p.write_text(json.dumps(detail,indent=1)+'\n')
    print('turns',len(events),'totals',dict(total))
if __name__=='__main__':
    if sys.argv[1:]==['--record']:measure()
    tabulate()
