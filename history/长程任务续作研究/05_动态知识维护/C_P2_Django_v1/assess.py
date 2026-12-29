"""Blind adjudication of the separate delivery diagnostic."""
from judge import *
from uncut import S,confirm
def rawpair(i):
    q=g.read(S/f'blind_{i}.json');idx=g.read(S/f'map_{i}.json')
    a,b=[g.read(S/f'{k}_{i}.json')for k in ('left','right')]
    assert set(idx)==set(a)==set(b)=={r['code']for r in q}
    for h in [a,b]:
        for k,v in h.items():
            assert len(v['A'])==(5 if i==1 else 7) and all(type(vv)is bool for vv in v['A'])
            assert type(v['extraA'])is bool and v['reason'] and v['citation']
    return q,idx,a,b
def diff(a,b):return a['A']!=b['A']or a['extraA']!=b['extraA']
def randomsample(i):
    q,idx,a,b=rawpair(i)
    items=sorted(k for k in idx if not diff(a[k],b[k]))
    random.Random(1229+i).shuffle(items)
    return items[:(len(items)+4)//5]
def see(i):
    q,idx,a,b=rawpair(i)
    for k,arm in idx.items():
        print(k,arm,a[k]['A'],b[k]['A'],diff(a[k],b[k]))
        for z in (a[k],b[k]):
            if not full(z,'A')or diff(a[k],b[k]):print(z['reason'])
            print(z['citation'])
    print('sample',randomsample(i))
def accept(i,save=False):
    q,idx,a,b=rawpair(i)
    rows=[];sample_=randomsample(i)
    dec=g.read(S/f'final_{i}.json')
    assert set(dec)<=set(a)
    for p in q:
        k=p['code'];arm=idx[k]
        row=g.read(S/f'T{i}'/arm/'result.json')
        main=g.read(RUN/f'T{i}'/arm/'result.json')
        assert row['parent']==sha(RUN/f'T{i}'/arm/'result.json')
        if diff(a[k],b[k])or not full(a[k],'A') or k in sample_:assert k in dec,k
        v=dec.get(k,a[k]);ans=row['answer']or dict(used=[],sources=[])
        ids={z['id']for z in p['packet']['docs']}if p['packet']else set()
        assert p['answer']==row['answer'] and p['packet']==(main['state']or {}).get('packet')
        refs=[set(z['refs'])for z in ans['sources']]
        outside=(set(ans['used'])|set().union(*refs))-ids
        rows.append(dict(code=k,arm=arm,issue=p['issue'],amount=row['total'],all=main['total']+row['total'],
             main_issue=main['issue'],mode=row['kind'],score=bool(full(v,'A')and not p['issue']),detail=v,
             missing=sorted(outside),used=ans['used'],refs=len(refs),grounded=sum(bool(x)and x<=ids for x in refs)))
    d={}
    for metric in ('item','packet'):
        def f(s):return [z for k in sorted(idx)for z in (s[k]['A']if metric=='item'else[full(s[k],'A')])]
        d[metric]=agreement(f(a),f(b))
    stable(S/f'ratings_{i}.json',dict(rows=rows,agreement=d,sample=sample_),save)
    files=[S/f'{n}_{i}.json'for n in ('map','blind','left','right','final','ratings')]+[S/'lock.json',P/'assess.py',P/'uncut_rules.md']
    files+=[z for z in (S/f'T{i}').rglob('*')if z.is_file() and z.name!='.DS_Store']
    if save:g.put(S/f'accepted_{i}.json',dict(utc=g.utc(),checked=True,files={str(z.relative_to(P)):sha(z)for z in files}))
    confirm(i)
    print(i,d,[(x['arm'],x['score'],x['amount'],x['missing'])for x in rows])
if __name__=='__main__':
    i=int(sys.argv[1])
    if sys.argv[2]=='show':see(i)
    else:accept(i,sys.argv[2]=='sign')
