"""Review aliases are unrelated between stages. All overrides require saved adjudication."""
from t3_validate import *
def validate(vv,n):
    for k in ['V','A']:
        assert len(vv[k])==n and all(type(x)is bool for x in vv[k])and type(vv['extra'+k])is bool
    for q in ['suppV','suppA']:
        assert len(vv[q])==2 and set(vv[q])<={'全','部分','未提','错误','无包','无稿'}
    assert vv['reason'] and vv['citation'] and type(vv['distortions'])is list
def good(vv,k):return all(vv[k])and vv['extra'+k]
def agree(a,b):
    assert len(a)==len(b)
    n=len(a)
    same=sum(x==y for x,y in zip(a,b))
    expect=(sum(a)*sum(b)+(n-sum(a))*(n-sum(b)))/n**2
    return dict(n=n,same=same,kappa=None if expect==1 else round((same/n-expect)/(1-expect),4))
def load(i):
    assert i==3
    rows=g.read(ROOT/f'audit_{i}.json')
    data=g.read(ROOT/f'blind/T{i}.json')
    a,b=[g.read(ROOT/f'reviews/T{i}_{k}.json') for k in ('left','right')]
    assert set(a)==set(b)=={x['code']for x in rows}=={x['code']for x in data}
    for z in [a,b]:
        for k in z:validate(z[k],5 if i==1 else 7)
    return rows,a,b
def display(i):
    rows,a,b=load(i)
    for r in rows:
        k=r['code']
        print(k,r['arm'],r['issue'],r['bad_refs'],r['unknown'],r['syntax'])
        for x in (a[k],b[k]):
            print(''.join('+'if t else '-'for t in x['V']+[x['extraV']]+x['A']+[x['extraA']]),x['distortions'],x['suppV'],x['suppA'])
            if not all(good(x,t)for t in ('V','A')):print(x['reason'])
def summary(i,sign=False):
    rows,a,b=load(i)
    verdict=g.read(ROOT/f'reviews/T{i}_final.json')
    assert set(a)==set(verdict)
    d={}
    for m_ in ('V','A'):
        for tag in ('items','all'):
            def vv(zz):return [n for k in sorted(zz)for n in (zz[k][m_] if tag=='items'else[good(zz[k],m_)])]
            d[m_+tag]=agree(vv(a),vv(b))
    for r in rows:
        k=r['code']
        val=verdict[k]
        validate(val,5 if i==1 else 7)
        assert val.get('decision')
        if not r['issued']:assert not any(val['A'])
        if r['final']is None:assert not any(val['V'])
        r['assessment']=val
        r['candidateV']=good(val,'V')
        r['V']=r['candidateV']and r['issued']
        r['A']=not r['issue']and good(val,'A')
        r['joint']=r['A']and r['V']
        r['unresolved']=bool(r['unknown']or r['fallback']or r['bad_refs'])
        r['expandedV']=r['V']and val['suppV']==['全','全']
        r['expandedA']=r['A']and val['suppA']==['全','全']
    for q in ['suppV','suppA']:
        d[q]=dict(n=2*len(a),same=sum(a[k][q][j]==b[k][q][j] for k in a for j in (0,1)))
    output=dict(rows=rows,agreement=d)
    stable(ROOT/f'ratings_{i}.json',output,sign)
    files=[p for p in (RUN/f'T{i}').rglob('*')if p.is_file()and p.name!='.DS_Store']
    files.extend(ROOT/k for k in ['lock.json','decide3.py','review.md','t3_validate.py',f'ratings_{i}.json',f'blind/T{i}.json',f'audit_{i}.json'])
    files.extend(ROOT/f'reviews/T{i}_{n}.json'for n in ['left','right','final'])

    packet=dict(pass_integrity=True,files={str(p.relative_to(ROOT)):sha(p)for p in sorted(files)})
    path=ROOT/f'signed_{i}.json'
    if sign:g.put(path,dict(packet,utc=g.utc()))
    assert all(g.read(path)[k]==val for k,val in packet.items())
    print(i,[(z['arm'],z['V'],z['A'],z['total'])for z in rows],d)
if __name__=='__main__':
    i=int(sys.argv[1])
    if sys.argv[2]=='show':display(i)
    else:summary(i,sys.argv[2]=='sign')
