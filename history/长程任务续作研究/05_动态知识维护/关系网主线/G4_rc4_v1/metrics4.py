from run4 import *
from collections import Counter
from statistics import median
from time import process_time as cpu
CONT=[2,3,8,9,11,12,13]
def audit():
    used={};threads=set();summary={};rows=[]
    for k in ALL:
        rec={a:read(saved(k,a)) for a in ARM}
        main=isinstance(k,int)
        for a,r in rec.items():
            b=r['bill'];token=r['request']
            if token not in used:
                assert b['thread'] not in threads
                threads.add(b['thread'])
                used[token]=(r['origin'],main,b)
            else:assert (r['origin'],main,b)==used[token]
            assert b['input']+b['output']==b['count']<=128000 and b['window']==475000
            assert r['package']<=16384
            src=r['input'];prior=src['上一份工作稿']
            leads=(r['packet'] or {}).get('仅供反查，不代表结论改变或来源已证实',[])
            positions=set()
            for link in leads:
                x,y=map(int,link['上稿字符区间'].split('–'))
                c=next(c for c in r['conditions'] if c['start']==x and c['end']==y)
                assert c['fragment']==prior[x:y]
                assert [link['变动线索'],link['上稿核对项'],link['来件']] in r['review'][c['key']]
                assert set(link.get('检索到的前期来源',[]))<=set(r['refs'])
                positions.add(c['key'])
            if a=='G':
                d=direct(src,r['t'],r['refs'],True)
                p=final_prompt(src,d[0])
                assert p==final_prompt(src,r['packet']) and sha(fmt(B.request('G',p,OUTPUT)))==token
                s=direct(src,r['t'],r['refs'],False)[1]
                assert set(s)<=set(r['review'])
                trigger=sorted(set(r['review'])-set(s))
            else:trigger=[]
            row=dict(k=k,arm=a,upper=len(r['conditions']),flagged=len(r['review']),sent=len(positions),cues=len(leads),expanded=trigger,
              package=r['package'],truncated=bool(a!='F' and (not r['packet'] or '核对附注' in r['packet'])),
              trace_bytes=len(fmt(r['trace']).encode()) if a=='G' else 0,unbound=r['unbound'],total=b['count'])
            rows.append(row)
        same=rec['S']['request']==rec['G']['request']
        summary[str(k)]=dict(same=same,prev_same=rec['S']['input']==rec['G']['input'],supp_same=rec['S']['packet']==rec['G']['packet'])
    def stats(items):
        return dict(n=len(items),**{k:sum(x[k] for x in items) for k in ['count','input','output','cached','reason','wall','retries']})
    costs={name:{a:stats([read(saved(k,a))['bill'] for k in group]) for a in ARM}
      for name,group in dict(**BATCH,all=range(1,16),continuation=CONT).items()}
    for name,target in [('physical',None),('newmain',True),('newcarry',False)]:
        costs[name]=stats([x for origin,main,x in used.values() if origin=='new' and (target==None or main==target)])
    actual=[read(p) for p in (P/'runs').rglob('usage.json')]
    assert sum(x['input']+x['output'] for x in actual)==costs['physical']['count']
    assert len(actual)==len(list((P/'runs').rglob('answer.json')))==costs['physical']['n']
    assert not list((P/'runs').rglob('unresolved.json'))
    assert costs['all']['F']['count']==read(OLD/'usage_totals.json')['by_batch']['total']['F']['count']
    def aggregate(a):
        span=[row for row in rows if row['k'] in CONT and row['arm']==a]
        return {key:sum(x[key] for x in span) for key in ('upper','flagged','sent','cues','trace_bytes')}|dict(expanded=sum(len(x['expanded']) for x in span))
    return dict(costs=costs,identity=summary,rows=rows,checks={a:aggregate(a) for a in 'SG'})
def bench():
    data={k:read(saved(k,'G')) for k in range(1,16)}
    sequences=[[1,2],[1,3],[4],[5],[6],[7,8,9],[10,11,12,13],[14],[15]]
    def cycle(a):
        total=0;peak=0;prior=0;start=cpu()
        for group in sequences:
            if a=='G':n=Graph(data[group[0]]['case'])
            for k in group:
                r=data[k];v=r['input'];w=r['work']
                if a=='G':
                    n.take(v,r['t'])
                    n.attach(w['body'],w['source_ids'],r['t'])
                    total+=len(v['本期新增'])
                else:
                    direct(v,r['t'],r['refs'],a=='D')
                    total+=len(v['截至当前的原件'])
        return (cpu()-start)*1000,total
    obs={k:[] for k in 'GSD'}
    n={}
    for i in range(16):
        for a in ('GSD','SDG','DGS')[i%3]:
            t,n[a]=cycle(a)
            if i:obs[a].append(t)
    return dict(notes='9 paths, shared root counted in both runs here only, 15 repetitions, graph includes attach and audit log; no calls, no file IO in timed region',reads=n,median_cpu_ms={k:median(v) for k,v in obs.items()},raw=obs)
if __name__=='__main__':
    m=audit();print(fmt(m['costs']));print(m['checks'])
    if '--save' in sys.argv:
        put(P/'metrics.json',m);t=bench();put(P/'cpu.json',t);print(t['median_cpu_ms'])
