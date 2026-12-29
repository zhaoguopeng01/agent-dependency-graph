"""Pinned observer. Execute only the requested gate, replay without any model."""
from claims import *
import re,time,random
from concurrent.futures import ThreadPoolExecutor
TASKS=[('T6a',1),('T6a',2),('T6b',2),('N2',1),('H2',1),('J4',1),('Science',1),('Science',2),('Science',3)]+[('M1',i) for i in range(1,5)]+[('M2',1),('M3',1)]
ARMS=('F','G')
LOCK=ROOT/'lock.json'
def locked():
    files=[ROOT/k for k in ['g4base.py','claims.py','scope.py','run.py','protocol.md']]
    for d in ('cases','grade','baseline'):
        files+=sorted(p for p in (ROOT/d).iterdir() if p.is_file())
    return dict(version='G4-rc3',parent='G4-rc2',seals=old(),trial=digest(Path(tr.__file__)),client=tr.identity(),
                tasks=TASKS,arms=ARMS,files={str(p.relative_to(ROOT)):digest(p) for p in files})
def inputs():
    return {c['id']:c for a in sorted((ROOT/'cases').glob('*.json')) for c in read(a)}
def stepnum(cid,i):
    return TASKS.index(('T6a' if (cid=='T6b' and i==1) else cid,i))+1
def spot(k,arm):return ROOT/'batches'/('%02d'%k)/arm
def call(folder,prompt,schema,live,spent):
    if spent+count(prompt)>=128000:raise ValueError('budget')
    if live:
        assert not folder.exists()
    if not live:assert (folder/'usage.json').is_file()
    msg,bill=tr.isolated(prompt,schema,folder,not live)
    assert bill['request_sha256']==sha(fmt(B.request('G',prompt,schema)))
    bill['count']=bill['input']+bill['output']
    assert spent+bill['count']<=128000 and count(msg)<=4096
    return json.loads(msg),bill
def invoke(k,a,live):
    folder=spot(k,a)
    case,i=TASKS[k-1]
    c=inputs()[case]
    net=Maintainer(case) if a=='G' else None
    state=c['initial'];prev=''
    for t in range(1,i):
        p=spot(stepnum(case,t),a)/'receipt.json'; rec=read(p)
        assert rec['prev']==prev and rec['visible']==make(c,t,state)
        if net:
            packet,meta=net.apply(rec['visible'],rec['answer'],t)
            assert rec['packet']==packet
            net.save(rec['writer'],t)
            assert fmt(net.n.trace)==fmt(rec['trace'])
        state=rec['writer']['body'];prev=digest(p)
    inp=make(c,i,state)
    names=evidence(inp)
    assert count(inp)<16384
    clock=time.perf_counter();cpu=time.process_time()
    ans=None;pkt=None;meta=None;bill={}
    if net:
        ans,bill['maintain']=call(folder/'maintain',net.prepare(inp),FORM,live,0)
        pkt,meta=net.apply(inp,ans,i)
    cost=count(dict(本次材料=inp,核对附注=pkt))
    assert cost<=16384
    spend=sum(z['count'] for z in bill.values())
    split=time.perf_counter()
    work,bill['use']=call(folder/'use',final_prompt(inp,pkt),OUTPUT,live,spend)
    if net:net.save(work,i)
    elapsed=time.perf_counter()
    out=dict(id=case,t=i,arm=a,lock=digest(LOCK),prev=prev,visible=inp,answer=ans,packet=pkt,meta=meta,
         writer=work,unbound=sorted(set(work['source_ids'])-set(names)),packet_tokens=cost,
         bill=bill,maint=spend,use=bill['use']['count'],total=spend+bill['use']['count'],
         trace=net.n.trace if net else [])
    if live:
        put(folder/'timing.json',dict(maint=split-clock,use=elapsed-split,cpu=time.process_time()-cpu))
        put(folder/'receipt.json',out)
        with (folder/'body.md').open('x') as f:f.write(work['body'])
    else:
        assert fmt(out)+'\n'==(folder/'receipt.json').read_text()
        assert (folder/'body.md').read_text()==work['body']
    print(k,case,i,a,spend,out['use'],out['unbound'],(meta or {}).get('reject',[]),flush=True)
    return out
def check(k):
    f,g=[invoke(k,a,False) for a in ARMS]
    x=dict(f['visible']);y=dict(g['visible'])
    x.pop('上一份工作稿');y.pop('上一份工作稿')
    assert x==y
    if f['t']==1:assert f['visible']==g['visible']
    assert len(set(z['thread'] for a in (f,g) for z in a['bill'].values()))==3
    return dict(k=k,lock=digest(LOCK),hashes=[digest(spot(k,a)/'receipt.json') for a in ARMS])
def gate(k):return ROOT/'batches'/('%02d'%k)/'gate.json'
if __name__=='__main__':
    op,*args=sys.argv[1:]
    if op=='freeze':
        assert not LOCK.exists()
        x=inputs();assert x['T6a']['steps'][0]==x['T6b']['steps'][0]
        for c in x.values():evidence(make(c,len(c['steps']),c['initial']))
        put(LOCK,locked());print(digest(LOCK));sys.exit()
    assert fmt(locked())+'\n'==LOCK.read_text()
    if op=='live':tr.install()
    for k in map(int,args):
        assert 1<=k<=len(TASKS)
        if op=='live':
            if k>1:assert read(gate(k-1))==check(k-1)
            with ThreadPoolExecutor(2) as ex:
                jobs=[ex.submit(invoke,k,a,True) for a in ARMS if not (spot(k,a)/'receipt.json').exists()]
                for j in jobs:j.result()
            put(gate(k),check(k))
        else:
            assert op=='check' and read(gate(k))==check(k)
