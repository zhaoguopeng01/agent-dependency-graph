"""Read-only incident diagnosis. Release requires a reason and a digest from a completed replay."""
from dispatch import *
def inspect_technical(m,c,k):
    p=pathfor(m,c,k); z=read(p/'final.json')
    report=replay(m,c,k)
    before=z['start']['work_hash'];bad=[];sig=[];commit=0
    for j in range(1,z['steps']+1):
        d=p/f'step{j:03d}';obs=read(d/'action.json');op=obs['action'];u=read(d/'usage.json')
        if obs['invalid']:
            assert before==obs['work_hash'] and not(op['writes'] or op['ops'] or op['reply'])
            bad.append([j,u['output'],u['stop']])
        sig.append(sha(fmt([op['ops'],obs['work_hash'],op['status'],obs['sent'],obs['invalid']])))
        commit+=int(bool(op['writes']))
        before=obs['work_hash']
    assert before==sha(fmt(z['work'])) and len(bad)==z['cost']['invalid']
    if z['status']=='stalled':assert len(set(sig[-5:]))==1 and len(sig)>=5
    if z['status']=='budget':assert report['tokens']>=MAX_UNITS or z['cost']['wall']>=MAX_TIME
    return dict(code=c,model=m,case=k,status=z['status'],steps=z['steps'],bad=bad,commits=commit,
         pages=z['pages_sent'],tokens=report['tokens'],seconds=report['wall'],sha256=report['sha256'])
def pending(n,verbose=False):
    for m in 'QG':
        for code,k in verify2()['schedule'][str(n)][m]:
            p=pathfor(m,code,k)/'final.json'
            if not p.exists():continue
            z=read(p)
            q=QC/str(n)/'exceptions'/f'{m}_{code}_{k}.json'
            if not verbose and q.exists():
                assert read(q)['sha256']==sha(p.read_bytes())
                continue
            if z['status']!='done' or z['cost']['invalid']>=(1 if verbose else 2) or z['start']['pages']!=z['pages_sent']:
                print(fmt(inspect_technical(m,code,k)))
def acknowledge(tag,digest,reason):
    m,c,k=tag.split('_'); n=int(c[1:])
    assert [c,k] in verify2()['schedule'][str(n)][m] and len(digest)>=10 and len(reason)>=12
    d=inspect_technical(m,c,k);assert d['sha256'].startswith(digest)
    q=QC/str(n)/'exceptions'/f'{tag}.json'
    assert not q.exists()
    put(q,dict(sha256=d['sha256'],time=utc(),action=reason,verified=d))
    print('recorded',tag)
if __name__=='__main__':
    if sys.argv[1]=='ack':acknowledge(*sys.argv[2:])
    else:pending(int(sys.argv[1]),len(sys.argv)>2)
