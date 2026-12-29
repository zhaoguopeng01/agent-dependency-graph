"""Supplement only. Never causes a change in an archived project or primary measurements."""
from replay5 import G5,encode,replay,clock,lapse
from cases5 import *
from reference5 import expected
from collections import Counter
from hashlib import sha256

def compute(job,values):
    seen=set()
    def access(p):
        seen.add(p)
        return values[p]
    return job(access),sorted(seen)

def forks(code):
    rows=replay(code,'full')
    chains=[('requires','install')]+([('fragments','body')] if code=='P3' else [])
    for t in range(1,len(rows)-1):
        for mid,out in chains:
            before=rows[t-1]['values']
            new=rows[t]['values']
            if new[mid]==before[mid]:continue
            jobs,_=recipe(code,before,False)
            src=sorted(set(before)-set(jobs))
            # Only the original chain is registered. A missing or bad production is injected at t.
            old,deps=compute(jobs[mid],before)
            assert old==before[mid]
            for failure in ['interrupted','misrecorded']:
                g=G5()
                for k in src:g.file(k,encode(before[k]))
                g.file(mid,encode(old),'result',groups=[deps])
                for k in src:
                    if before[k]!=new[k]:g.file(k,encode(new[k]))
                receipt=before
                if failure=='misrecorded':
                    _,deps=compute(jobs[mid],new)
                    g.file(mid,encode(old),'result',groups=[deps])
                    receipt=new
                base=g.checkpoint()
                for when in [t,t+1]:
                    live=G5.restore(base)
                    current=rows[when]['values']
                    for k in src:
                        if current[k]!=new[k]:live.file(k,encode(current[k]))
                    # The consumer gets only visible sources and the candidate historical value.
                    visible={k:current[k] for k in src}
                    cached=json.loads(live._body14(mid))
                    assert cached==old
                    jobs,_=recipe(code,visible,False)
                    fresh,read=compute(jobs[mid],visible)
                    assert read==deps
                    raw=jobs[out]({**visible,mid:cached}.__getitem__)
                    checked=jobs[out]({**visible,mid:fresh}.__getitem__)
                    log_ok=all(visible[k]==receipt[k] for k in deps)
                    graph_ok=live.state_of(mid)['current']
                    assert not live.state_of(mid)['can_authorize']
                    yield dict(project=code,period=t,at=when,time='same' if when==t else 'next',
                         label=rows[when]['label'],failure=failure,middle=mid,end=out,
                         repeated=all(current[p]==new[p] for p in deps),
                         graph_ok=graph_ok,log_ok=log_ok,old=raw,rebuilt=checked)

def report():
    stats={};details=[]
    for code in PKG:
        observations=list(forks(code))
        oracle=expected(code)
        for entry in observations:
            valid=oracle[entry['at']][entry['end']]
            assert entry.pop('rebuilt')==valid
            bad=entry.pop('old')!=valid
            entry['would_err']=bad
            details.append(entry)
            for name,ok in [('blind',True),('G5',entry['graph_ok']),('receipt',entry['log_ok']),('recompute',True)]:
                k=entry['failure']+'/'+entry['time']+'/'+name
                agg=stats.setdefault(k,Counter())
                agg.update(cases=1,would_err=int(bad),halt=int(not ok),
                           wrong=int(bad and ok and name!='recompute'),restored=int(bad and name=='recompute'),
                           extra_halt=int(not ok and not bad),recomputed=int(name=='recompute'),
                           unchanged=int(entry['repeated']),unchanged_wrong=int(entry['repeated'] and bad and ok and name!='recompute'))
    return dict(stats=stats,details=details)
if __name__=='__main__':
    start=clock()
    data=report()
    ms=lapse(start)
    with open('faults.json','x') as f:json.dump(data,f,ensure_ascii=False,indent=1)
    with open('fault_cost.json','x') as f:json.dump(dict(cpu_ms=ms[0],wall_ms=ms[1],scope='entire supplementary diagnosis including scoring, not per arm'),f)
    for k,v in data['stats'].items():print(k,*v.values())
