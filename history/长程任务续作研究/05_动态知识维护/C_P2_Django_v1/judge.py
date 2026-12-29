"""Separate source semantics from delivery under the declared cap."""
from audit import *
def valid(v,n):
    for key in ('V','A'):
        assert len(v[key])==n and all(type(z)is bool for z in v[key])
        assert type(v['extra'+key])is bool
    assert v['reason'] and v['citation']
def full(v,k):
    return all(v[k])and v['extra'+k]
def pair(i):
    anonym=g.read(P/'blind'/f'T{i}.json')
    codes={x['code'] for x in anonym}
    a,b=[g.read(P/'reviews'/f'T{i}_{key}.json')for key in ('left','right')]
    assert set(a)==set(b)==codes
    n=5 if i==1 else 7
    for h in (a,b):
        for v in h.values():valid(v,n)
    return a,b
def difference(a,b):
    return any(a[k]!=b[k]for k in ('V','A','extraV','extraA'))
def sample(i):
    a,b=pair(i)
    keys=sorted(k for k in a if not difference(a[k],b[k]))
    random.Random(20261219+i).shuffle(keys)
    return keys[:(len(keys)+4)//5]
def show(i):
    a,b=pair(i)
    for r in g.read(stats(i))['rows']:
        k=r['code']
        print(k,r['arm'],r['issue'],[''.join('+'if z else '-'for z in v['V']+v['A'])for v in [a[k],b[k]]],difference(a[k],b[k]))
        for v in (a[k],b[k]):
            if difference(a[k],b[k]) or not full(v,'V')or (not r['issue'] and not full(v,'A')):print(v['reason'])
            if not r['issue']:print(v['citation'])
    print('sample',sample(i))
def agreement(a,b):
    n=len(a);same=sum(x==y for x,y in zip(a,b))
    expected=(sum(a)*sum(b)+(n-sum(a))*(n-sum(b)))/n**2
    return dict(n=n,same=same,kappa=round((same/n-expected)/(1-expected),4)if expected!=1 else None)
def finalize(i,save=False):
    rows=g.read(stats(i))['rows']
    a,b=pair(i)
    review=g.read(P/'reviews'/f'T{i}_final.json')
    assert set(review)<=set(a)
    for r in rows:
        k=r['code']
        if difference(a[k],b[k])or k in sample(i)or r['issue']or not full(a[k],'V')or not full(a[k],'A'):assert k in review,k
        v=review.get(k,a[k]);valid(v,5 if i==1 else 7)
        r['assessment']=v
        r['nativeV']=full(v,'V')
        r['V']=r['nativeV'] and r['issue']in ('','over_output','empty')
        r['A']=not r['issue']and full(v,'A')
    d={}
    for metric in 'VA':
        for mode in ['items','packets']:
            def choices(h):return [z for k in sorted(h)for z in (h[k][metric]if mode=='items'else[full(h[k],metric)])]
            d[metric+mode]=agreement(choices(a),choices(b))
    stable(P/f'ratings_{i}.json',dict(rows=rows,agreement=d,sample=sample(i)),save)
    pinned=['lock.json','audit.py','judge.py','review_rules.md',f'audit/T{i}.json',f'blind/T{i}.json',f'ratings_{i}.json']
    pinned.extend(str(p.relative_to(P)) for p in (RUN/f'T{i}').rglob('*') if p.is_file()and p.name!='.DS_Store')
    pinned.extend([f'reviews/T{i}_{role}.json'for role in ('left','right','final')])
    gate=P/f'approved_{i}.json'
    x=dict(files={k:sha(P/k) for k in sorted(pinned)},ok=True)
    if save:g.put(gate,dict(x,utc=g.utc()))
    assert all(g.read(gate)[k]==v for k,v in x.items())
    print(i,[(r['arm'],r['nativeV'],r['V'],r['A'],r['total'])for r in rows],d)
    return rows
if __name__=='__main__':
    i=int(sys.argv[1])
    if sys.argv[2]=='show':show(i)
    else:finalize(i,sys.argv[2]=='sign')
