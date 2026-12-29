"""Post-score source delivery and failure analysis. Read only, apart from new descriptive tables.
No additional calls. Complete document = all raw chunks were in the prompt, not proof of comprehension.
"""
from independent import D,A,h,read,save,exact,f
import statistics,collections,re,sqlite3,math,sys
from scipy.stats import beta
ARMS=['initial','small','full','repeat','fresh','evidence','reminder']
def counter(k,a,j):
    if a=='reminder':return D/('reminder/reviews/item-%03d'%SUB['review'].index([k,j]))
    return D/('ratings/item-%04d'%PLAN['judging'].index([k,a,j]))
def base(k,a):
    return D/'reminder'/'runs'/k if a=='reminder' else D/'runs'/k/a
PLAN=read('experiment.lock.json')
SUB=read('reminder/lock.json')
def derive():
    docs=sqlite3.connect((D/'assets/office.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
    tasks=read('allocation.json')['tasks'];refs=read('assessment/key.json')
    records=read('analysis/items.json')+read('reminder/items.json')
    timing=read(A/'local_times.json')
    with_time=collections.Counter()
    for ev in timing['events']:with_time[ev['key'],ev['arm']]+=ev['tool']
    # Use original write timestamps on first run only. Reuse those stored durations after copying archives.
    timer=D/'reminder/tool_times.json'
    if not timer.exists():
        assert '--local-timing' in sys.argv
        raw=[]
        for k in SUB['order']:
            for p in sorted(base(k,'reminder').glob('turn-*/observation.txt')):
                result=p.with_name('result.json')
                first=result.stat().st_mtime_ns;end=p.stat().st_mtime_ns
                assert end>=first
                raw.append([k,p.parent.name,first,end])
        save(timer,raw)
    for k,turn,first,end in read(timer):with_time[k,'reminder']+=(end-first)*1e-9
    assert len(records)==189
    extra=[];items={}
    for r in records:
        k,a=r['id'],r['arm']
        src=base(k,a); t=tasks[k]
        z=read(src/'final.json')
        prompts=[read(p)['messages'][0]['content']for p in sorted(src.glob('turn-*/request.json'))]
        assert len(prompts)==z['turns']
        logs=[p.read_text() for p in sorted(src.glob('turn-*/observation.txt'))]
        attached=set(z['attached'])
        fetched=set().union(*(x['seen'] for x in z['trace']))
        def body(i):
            s=docs.execute('select raw from docs where id=?',(i,)).fetchone()[0]
            s=s.replace('\\n','\n').replace('\r\n','\n').replace('\r','\n')
            assert len(s)>80
            return [s[x:x+10000] for x in range(0,len(s),10000)]
        def covered(i,texts):
            return all(any(segment in output for output in texts) for segment in body(i))
        nums=[t['initial']]+t['packet']
        whole=[i for i in nums if f(i) in attached or covered(i,logs)]
        final=[i for i in nums if covered(i,prompts[-1:])]
        # Cross-check actual model inputs rather than only tool ids or return files.
        ever=[i for i in nums if covered(i,prompts)]
        assert whole==ever,(k,a)
        raw=[read(counter(k,a,j)/'review.json')for j in (0,1)]
        all_new=int(set(t['packet'])<=set(ever))
        n_facts=len(refs[k]['rubric'])
        estimate=dict(key=k,arm=a,steps=len(logs),tool_seconds=with_time[k,a],
            unprompted_files=len(fetched),overfive=len(fetched)>5,complete_new_count=len(set(ever)&set(t['packet'])),
            all_raw_new=all_new,all_raw_initial=t['initial']in ever,raw_every=len(ever)==len(nums),
            final_raw_new=set(t['packet'])<=set(final),final_raw_every=len(final)==len(nums),
            missing_from_final=[f(i)for i in nums if i not in final],
            no_ops=int(not logs),folded=any(' are folded. Any past page' in s for s in prompts),
            core_only=all(x['core'] for x in raw),both_usable=all(x['usable'] for x in raw),
            any_errors=any(x['errors'] for x in raw),both_errors=all(x['errors'] for x in raw),
            any_rule_missing=bool(r['missed_by_either']),
            both_main_diff=raw[0]['core']!=raw[1]['core'],errors_diff=raw[0]['errors']!=raw[1]['errors'],
            above90=int(r['fulfilled']>=.9-1e-8),total_criteria=2*n_facts,meeting_criteria=2*n_facts-sum(len(x['failed'])for x in raw))
        assert r['correct']==(estimate['core_only'] and not estimate['any_errors'])
        assert all_new<=r['all_new'] and abs(estimate['meeting_criteria']/estimate['total_criteria']-r['fulfilled'])<1e-9
        items[k,a]={**r,**estimate};extra.append(estimate)
    docs.close()
    save('analysis/raw_delivery.json',extra)
    return items,refs
def cp_delta(n,wins,losses):
    # Marginal 97.5% exact intervals; Bonferroni lower bound for simultaneous coverage is 95%.
    lo=lambda x:float(beta.ppf(.0125,x,n+1-x))if x else 0.
    hi=lambda x:float(beta.ppf(.9875,x+1,n-x))if x<n else 1.
    return [lo(wins)-hi(losses),hi(wins)-lo(losses)]
def report():
    items,refs=derive()
    analysis={}
    for g in ('update','process'):
        keys=sorted(k for k in refs if refs[k]['family']==g)
        tab={};pairs={}
        for a in ARMS:
            z=[items[k,a] for k in keys]
            ss='ok shape ok_trace correct practical disagree fact_agree n_facts all_new new_seen assigned_new all_raw_new complete_new_count all_raw_initial raw_every final_raw_new final_raw_every no_ops overfive folded core_only both_usable any_errors both_errors both_main_diff errors_diff above90 turns input output cached seconds tool_seconds'
            d={s:sum(r[s]for r in z)for s in ss.split()}
            d.update(mean_facts=statistics.mean(r['fulfilled'] for r in z),median_exposed=statistics.median(r['unprompted_files']for r in z),
                tokens=d['input']+d['output'],median_tokens=statistics.median(r['input']+r['output']for r in z),
                not_complete=[r['id']for r in z if not r['all_raw_new']],unseen_latest=[r['id']for r in z if not r['final_raw_new']])
            tab[a]=d
        for x,y in [('evidence','full'),('reminder','full'),('fresh','full'),('full','small'),('repeat','full')]:
            details={}
            for var in ['ok','correct','practical','core_only','all_raw_new','both_usable']:
                details[var]=dict(plus=[k for k in keys if items[k,x][var] and not items[k,y][var]],
                    minus=[k for k in keys if not items[k,x][var] and items[k,y][var]])
            diff=[items[k,x]['fulfilled']-items[k,y]['fulfilled']for k in keys]
            details['mean_facts']=dict(delta=statistics.mean(diff),up=sum(d>1e-8 for d in diff),down=sum(d< -1e-8 for d in diff))
            pairs[x+'-'+y]=details
        n=len(keys)
        main=read(A/'results.json')[g]['paired']['evidence_vs_full']['ok']
        print(g,'n',n,'cost, delivered (ever/last), core votes, any error, strict, mean-facts')
        for a,d in tab.items():
            print(a,*[d[s]for s in 'turns tokens all_raw_new final_raw_new raw_every final_raw_every no_ops overfive core_only any_errors ok'.split()],
                  round(100*d['mean_facts'],1),round(d['seconds'],1),round(d['tool_seconds'],2))
        analysis[g]=dict(n=n,arms=tab,changes=pairs,strict_difference_conservative_reference_interval=cp_delta(n,main['wins'],main['losses']))
    analysis['meeting_reference_interval']=cp_delta(24,0,0)
    save('analysis/mechanism.json',analysis)
if __name__=='__main__':report()
