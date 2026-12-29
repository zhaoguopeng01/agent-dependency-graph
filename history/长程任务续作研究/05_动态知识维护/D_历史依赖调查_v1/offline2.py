"""No model. Freeze denominator and routing before labels meet ranked packets."""
from standards2 import *
import time,statistics,resource
def collect(plan,X):
    table={};metrics={};before=time.monotonic()
    for p in P:
        t0=time.monotonic();a=Archive()
        for x in load(p):
            if x['id'] in plan:
                assert x['j']==len(a.hist) and all(k not in a.hist for k in (x['id'],))
                ranks=a.rank(x)
                subset={}
                for m,ordered in ranks.items():
                    chosen,total,skipped=pack(x,[a.hist[i]for i in ordered])
                    assert len(ordered)==len(chosen)+skipped
                    subset[m]=dict(order=ordered,sent=[z['id']for z in chosen],tokens=total,skipped=skipped)
                table[x['id']]=dict(position=x['j'],methods=subset)
            a.add(x)
        metrics[p]=dict(total_s=round(time.monotonic()-t0,4),n=len(a.hist),vocab_title=len(a.topic.posting),vocab_body=len(a.body.posting))
        print('routed',p,metrics[p],flush=True)
    assert set(table)==set(plan)
    return table,metrics
def analyze(plan,X,table,support):
    by=defaultdict(list);allrows=[]
    for k,z in table.items():
        meta=plan[k];cr=meta['core'];assert X[k]['j']==z['position']
        eq=set(support.get(k,[]));gapped=bool(eq);d=X[k]
        for method,w in z['methods'].items():
            delivered=w['sent'];order=w['order']
            assert len(set(delivered))==len(delivered) and set(delivered)<=set(order)
            targets=sorted(eq.intersection(delivered))
            rank=min([i+1 for i,t0 in enumerate(order)if t0 in eq],default=0)
            assert w['tokens']==packsize(d,[X[i]for i in delivered])<=PACK
            assert all(X[i]['j']<d['j'] and X[i]['project']==d['project'] for i in order)
            row=dict(project=d['project'],decision=k,method=method,dependency=cr,prior_messages=d['j'],candidates=len(order),sent=len(delivered),skipped=w['skipped'],
                    tokens=w['tokens'],extra=w['tokens']-z['methods']['C']['tokens'],
                    first=order[0] if order else '',first_support_rank=rank or '',supports=' '.join(targets),hit=int(bool(targets))if gapped else '',
                    launch_hit=int(meta['start']in delivered),would_cover=int(cr=='current'or bool(targets)) if cr!='unknown'else '',
                    qualified=int(bool(targets)and(k not in ('F22866','F23229')or meta['required']in delivered)) if gapped else '')
            if cr!='unknown':by[method].append(row)
            allrows.append(row)
    result=[]
    for method in METHODS:
        rr=by[method];assert len(rr)==69
        result.append(dict(method=method,necessary=sum(r['hit']or 0 for r in rr),
            sufficient=sum(r['would_cover']for r in rr),first=sum(r['first_support_rank']==1 for r in rr),
            no_limit=sum(bool(r['first_support_rank']) for r in rr),
            stricter=sum(r['qualified']or 0 for r in rr),
            launches=sum(r['launch_hit']for r in rr),unchanged_with_extras=sum(r['sent']>0 and r['dependency']=='current' for r in rr),
            total=sum(r['tokens']for r in rr),extra=sum(r['extra']for r in rr),extra_on_current=sum(r['extra']for r in rr if r['dependency']=='current'),
            docs=sum(r['sent']for r in rr),median=int(statistics.median(r['tokens']for r in rr)),largest=max(r['tokens']for r in rr),
            missed=' '.join(r['decision'] for r in rr if not r['would_cover'])))
    return result,allrows
def main():
    plan,support=prefreeze();X=db()
    if '--verify'in sys.argv:assert (B2/'routes.json').is_file()
    data,metrics=collect(plan,X)
    record(B2/'routes.json',data)
    result,allrows=analyze(plan,X,data,support)
    save_csv(B2/'routes.csv',allrows);save_csv(B2/'retrieval.csv',result)
    if not (B2/'index_clock.json').exists():record(B2/'index_clock.json',dict(utc=utc(),wall=metrics,peak_rss_mac_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    for r in result:print(r['method'],r['necessary'],r['stricter'],r['launches'],r['extra'],r['missed'])
if __name__=='__main__':main()
