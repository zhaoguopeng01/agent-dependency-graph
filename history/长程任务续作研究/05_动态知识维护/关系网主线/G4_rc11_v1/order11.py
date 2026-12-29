"""Page-order stress. Never change proposal order or task; permute only locations.
This evaluates sensitivity; it must not be used to choose a best permutation."""
from checklayout11 import *
from itertools import permutations
from statistics import mean

def result():
    require(frozen()==read(ROOT/'layouts.lock.json'),'projection')
    locked=read(ROOT/'layout_result.json')
    out={}
    for t in (2,6):
        n,z=fixture(t);pages=answers(t)
        runs=[];metrics={}
        for m in ('original','directory','first','shared'):
            s=n.prepare(z,3,mode=m)
            start=deepcopy(s.views)
            for perm in permutations(range(3)):
                s.views=[deepcopy(start[i]) for i in perm]
                if m!='original':
                    for j,v in enumerate(s.views):
                        v['text']=make_base(s.z,s.plan,[s.rows[k] for k in s.rows if k in v['keys']],v['sources'])+directory(s,v,j)
                require(s.rebuild()==s.plan['tasks'][0],'reconstruction')
                s.identity=fp([s.views,s.rows,s.sources,s.stamp,s.plan])
                job=n.review(s,pages)
                require(not job['unseen_or_invalid'],'missing evidence')
                base=set(locked[str(t)]['required'])
                require(base<=set(job['held']),'review dropped')
                runs.append(dict(mode=m,order=list(perm),held=len(job['held']),extra=len(set(job['held'])-base)))
            x=[r['extra'] for r in runs if r['mode']==m]
            metrics[m]=[min(x),round(mean(x),2),max(x)]
        out[str(t)]=dict(bounds=metrics,records=runs)
    return out
if __name__=='__main__':
    a=result()
    print([x['bounds'] for x in a.values()])
    write(ROOT/'order_result.json',a)
