"""Separate incremental bookkeeping from reading model input. No model calls, no LLM labels in the updater."""
from continue3 import *
from lookup3 import *
from guard1 import readcsv
from survey import save_csv
import statistics,time
OUT0=B3/'maintenance'
def check(period,repeat):
    flow=series('maven');flow=[x for x in flow if x['ts']<('2025-05-01' if period=='Q1'else '2025-09-01')]
    frozen=g.read(B3/'c/routes.json')
    targets={k for k,v in g.read(B3/'c/tasks.json').items() if v['period']==period}
    links={k:[]for k in ('K','R')};totals=Counter();down=Counter();mins={}
    idx=Archive();ann=[];decs=[];refs={}
    start=time.process_time_ns
    for x in flow:
        k=x['id'];s=x['subject']
        if k in targets:
            start_q=start()
            # H: latest normalized opener, fallback to BM if there is no exact match.
            opening0=next((i for i in reversed(idx.openers) if norm(idx.hist[i]['subject'])==norm(s)),None)
            r={'Root':[opening0]}if opening0 else idx.rank(x)
            a=current(idx,x,r)
            base=list(dict.fromkeys([a]+idx.thread[idx.hist[a]['thread']][::-1]))if a else []
            totals['base_title_thread']+=start()-start_q
            start_q=start()
            key=entity(s)
            def matched(seq):
                return next((n for n in reversed(seq)if includes(phrase(idx.hist[n]['subject']),key)),None)
            news=matched(ann);dec=matched(decs)
            extra=sorted([n for n in (news,dec)if n and n not in base],key=lambda n:idx.hist[n]['j'],reverse=True)
            totals['K_lookup']+=start()-start_q
            start_q=start();orig=refs.get(dec)
            other=[orig]if orig and orig not in base+extra else []
            totals['R_lookup']+=start()-start_q
            for method,u in [('H',base),('K',base+extra),('R',base+extra+other)]:
                before=start()
                z,n,skip=pack(x,[idx.hist[y]for y in u])
                totals['pack_'+method]+=start()-before
                actual=[y['id']for y in z];assert dict(sent=actual,tokens=n,skipped=skip)==frozen[k][method]
                if method!='H':links[method].append([k,actual[len(base):]])
                down[method+'_pack']+=n
                down[method+'_selections']+=len(actual)
            down['ann_matched']+=bool(news);down['decision_matched']+=bool(dec)
            down['decision_diff']+=frozen[k]['K']['sent']!=frozen[k]['H']['sent']
            down['extra_diff']+=frozen[k]['R']['sent']!=frozen[k]['K']['sent']
            mins[k]=[news,dec,orig]
        before=start()
        want=False
        if not RE.match(s):
            if re.search(r'(?i)\[(?:ann|announce|announcement)\]',s):ann.append(k)
            if VOTE.search(s)and RESULT.search(s)and not re.search(r'(?i)\brelease\b|\d+\.\d+',s):
                decs.append(k);want=True
        totals['K_update']+=start()-before
        if want:
            before=start();refs[k]=current(idx,x,idx.rank(x));totals['R_update']+=start()-before
        before=start();idx.add(x);totals['common_index']+=start()-before
    assert targets==mins.keys()
    return dict(period=period,n=len(flow),queries=len(mins),announcements=len(ann),nonrelease=len(decs),backlinks=sum(bool(v)for v in refs.values()),
            refs_bytes=len(g.fmt(refs).encode()),keys_bytes=len(g.fmt([ann,decs]).encode()),**down),{k:round(v/1e6,4)for k,v in totals.items()}
def run():
    rows=[]
    for p in ('Q1','MJJ'):
        meta,first=check(p,0)
        repeats=[check(p,t)for t in range(1,4)]
        assert all(z[0]==meta for z in repeats)
        rows.append(meta)
        times={k:round(statistics.median(z[1][k]for z in repeats),4)for k in first}
        path=OUT0/(p+'.json')
        if not path.exists():record(path,dict(meta=meta,utc=utc(),CPU_ms=times,warmup=first,repeats=[r[1]for r in repeats]))
        assert g.read(path)['meta']==meta
        print(p,meta,g.read(path)['CPU_ms'],flush=True)
    save_csv(OUT0/'counts.csv',rows)
if __name__=='__main__':run()
