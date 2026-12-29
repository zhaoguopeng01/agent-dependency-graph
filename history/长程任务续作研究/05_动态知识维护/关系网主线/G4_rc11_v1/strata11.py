"""Post-hoc diagnostic only. Counts direction changes versus assessment.
Do not use a tier as permission to approve unrelated material."""
from compare11 import *
from collections import Counter
def cojudged():
    out={}
    for stem in ['judgment','extra']:
        a,b=[read(ROOT/(stem+'_'+who+'.json')) for who in ('A','B')]
        for key in a:
            out[key]=a[key][0] if a[key][0]==b[key][0] else '分歧'
    return out
def readout():
    methods,costs=extend()
    gold,amb,far,old,*_=score11._reference();judged=cojudged()
    result={}
    for name,entries in methods.items():
        sets=[score11._predict(p)[0]['reviewable'] for p in entries]
        count=Counter(k for x in sets for k in x)
        bins={}
        for k in range(1,4):
            subset={p for p,n in count.items() if n==k}
            legacy=dict(Counter(old[p] for p in subset if p in old))
            check=dict(Counter(judged[fp(p)[:9]] for p in subset if p not in old))
            bins[str(k)]=dict(total=len(subset),confirmed=len(subset&gold),legacy=legacy,additional=check)
        result[name]=bins
    return result
if __name__=='__main__':
    a=readout();write(ROOT/'strata_result.json',a)
    for name,v in a.items():
        print(name,[(row['total'],row['confirmed'],row['legacy'].get('不成立',0),row['additional'].get('不成立',0)) for row in v.values()])
