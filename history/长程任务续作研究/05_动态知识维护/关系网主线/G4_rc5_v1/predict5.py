from fields5 import *
from test5 import cases
def lock():
    result={}
    for k in K:
        v,cs,h=load(k)
        g,z=compute(v,cs,audit=True)
        assert g==compute(v,cs,'scan')[0]
        assert all(not z.n.get(key) for key in z.n.fields)
        result[str(k)]=dict(source=h,**g,counts=z.counts,graph=sha(fmt(z.n.trace)))
    return dict(base=check_base(),code={f:digest(HERE/f) for f in ('common5.py','directed5.py','fields5.py','predict5.py','test5.py','protocol.md')},
                tests=cases(),cases=result)
if __name__=='__main__':
    pred=lock()
    put(HERE/'predict.lock.json',pred)
    print(digest(HERE/'predict.lock.json'))
    for k,r in pred['cases'].items():print(k,len(r['rows']),sum(x['review'] for x in r['rows']))
