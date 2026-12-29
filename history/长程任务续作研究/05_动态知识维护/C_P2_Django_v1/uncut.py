"""Separate authorized diagnostic, no writes to frozen method runs."""
from trial import *
S=P/'uncut'
def pins2():
    return dict(lock=sha(P/'lock.json'),probe=sha(P/'uncut.py'),design=sha(P/'uncut.md'),
         t1={a:sha(RUN/'T1'/a/'result.json')for a in ORDER})
def single(i,arm,live):
    home=S/f'T{i}'/arm
    path=RUN/f'T{i}'/arm/'result.json'
    r=g.read(path)
    s=r['state']
    ans=r['answer'];fees=[]
    if ans:
        kind='reuse'
    elif not s or s['hold']:kind='no_candidate'
    else:
        assert r['issue']in ('over_packet','budget')
        kind='supplement'
        prompt=WRITER+'\n'+g.fmt(s['packet'])
        ans=json.loads(call(home/'reader',prompt,WRITE,live,fees))
        assert g.read(home/'reader/request.json')==g.bridge.request('G',prompt,WRITE)
        raw,=(home/'reader').glob('try*/answer.json')
        audit_=g.read(raw)['raw']['audit']
        assert audit_['per_call_ephemeral'] and audit_['isolated_dynamic_tools'] and not audit_['inherited_sources'] and not audit_['tools_requested']
    out=dict(kind=kind,arm=arm,parent=sha(path),packet_sha=g.sha(g.fmt(s['packet']))if s else None,answer=ans,
        bills=fees,total=cap(fees),size=count(ans)if ans else None)
    stable(home/'result.json',out,live)
    print(i,arm,kind,out['total'],out['size'],flush=True)
    return out
def confirm(i):
    path=S/f'accepted_{i}.json'
    rec=g.read(path)
    assert rec['checked'] and all(sha(P/k)==v for k,v in rec['files'].items())
def stage2(i,live):
    assert i in (1,2) and g.read(S/'lock.json')['pins']==pins2() and pins()==g.read(P/'lock.json')['pins']
    if i>1:confirm(1)
    if live:g.install()
    arms=ORDER[i-1:]+ORDER[:i-1]
    with ThreadPoolExecutor(max_workers=2 if live else 1)as pool:
        out=list(pool.map(lambda a:single(i,a,live),arms))
    rows=[];idx={}
    for v in out:
        a=v['arm'];r=g.read(RUN/f'T{i}'/a/'result.json')
        public=g.sha('delivery'+v['parent'])[:9]
        idx[public]=a
        rows.append(dict(code=public,packet=r['state']['packet']if r['state']else None,answer=v['answer'],
                         issue='over_output' if (v['size'] or 0)>4096 else ('' if v['answer']else 'no_candidate')))
    random.Random(80031+i).shuffle(rows)
    stable(S/f'blind_{i}.json',rows,live)
    stable(S/f'map_{i}.json',idx,live)
if __name__=='__main__':
    assert __debug__
    mode=sys.argv[1]
    if mode=='freeze':
        assert not (S/'T1').exists()
        g.put(S/'lock.json',dict(utc=g.utc(),pins=pins2()))
    else:
        assert mode in ('live','replay')
        stage2(int(sys.argv[2]),mode=='live')
