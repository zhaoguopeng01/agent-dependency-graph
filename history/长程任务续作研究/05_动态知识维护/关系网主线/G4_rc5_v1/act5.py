from fields5 import *
import run4,roles4
from offline5 import ensure
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import secrets
BATCH=[(9,13),('wrong2','wrong3'),(14,15)]
FOLDER=HERE/'actions'
PIN=FOLDER/'input.lock.json'
def sources(k):
    prev=read(run4.saved(k,'G'))
    rec,network,pr=run4.context(k,'G')
    assert all(fmt(val)==fmt(prev[key]) for key,val in rec.items())
    assert prev['request']==sha(fmt(B.request('G',pr,OUTPUT)))
    return prev,network.n
def decode(raw):
    oldbody=raw['input']['上一份工作稿']
    seg=old.draft(oldbody,raw['t']-1)
    assert seg==raw['conditions']
    cs=[]
    for d in seg:
        assert d['fragment']==oldbody[d['start']:d['end']]
        cs.append(dict(事项=d['key'],仅指此条件=d['fragment'],适用范围='',状态='前稿待核',依据=[dict(id='DRAFT',start=d['start'],end=d['end'],quote=d['fragment'])]))
    return cs
def submit(v,pkt,seg,picked):
    packet=deepcopy(pkt)
    slots=[[x['start'],x['end']] for x in seg if x['key'] in picked]
    assert len(slots)==len(picked)
    rem=[]
    if slots:
        key='上期工作稿建议复核区间（左闭右开字符，未列不代表有效）'
        packet[key]=slots
        while slots and count(packet)>620:rem.insert(0,slots.pop())
        if not slots:del packet[key]
    size=count(dict(本次材料=v,核对附注=packet))
    assert count(packet)<=620 and size<=16384
    msg=final_prompt(v,packet)
    return dict(packet=packet,selected=sorted(picked),removed=rem,package=size,prompt=msg,request=sha(fmt(B.request('G',msg,OUTPUT))))
def assemble(k):
    prev,n=sources(k);v=prev['input'];seg=prev['conditions'];cs=decode(prev)
    pkt=deepcopy(prev['packet'])
    pkt.pop('仅供反查，不代表结论改变或来源已证实',None)
    pkt['分开核对']=roles4.CHECK
    pos=roles4.excerpts(v)
    if pos:
        assert all(evidence(v)[r][a:b]==q for r,a,b,q in pos)
        pkt['本期结果原文位置']=pos
    g,z=compute(v,cs,net=n,space='delivery',audit=True)
    direct,_=compute(v,cs,'scan')
    assert g==direct
    # Bridge each review output to its actual prior span. Keep candidates separate from decisions.
    assert all(n.record(('condition',c['事项']))['value']['fragment']==c['仅指此条件'] for c in cs)
    n.begin('candidate-view',prev['t'])
    for i,c in enumerate(cs):
        key=('point',c['事项'])
        n.link(('condition',c['事项']),key)
        n.link(z.key('review:'+str(i)),key)
        n.put(key,needs(z.value('review:'+str(i))),['DRAFT','TASK'],status='pending',scope='slot only')
    n.commit()
    selected={x['事项'] for x in cs if n.record(('point',x['事项']))['value']}
    arms={'C':submit(v,pkt,seg,set(prev['review'])),'G':submit(v,pkt,seg,selected)}
    assert arms['G']==submit(v,pkt,seg,{r['key'] for r in direct['rows'] if r['review']})
    assert n.links_at(len(n.trace))==dict(n.links)
    if not cs:
        assert arms['C']==arms['G']
        assert arms['G']['request']==read(V4/f'roles/{k}/result.json')['request']
    return dict(k=k,parent=digest(run4.saved(k,'G')),input=v,segments=len(cs),rules=g,log=n.trace[-3:],arms=arms)
def plan():
    assert read(HERE/'offline_gate.json')==json.loads(fmt(ensure()))
    assert tr.identity()==read(V4/'lock.json')['client']
    return dict(code=digest(HERE/'act5.py'),agreement=digest(HERE/'live.md'),gate=digest(HERE/'offline_gate.json'),
                cases={str(k):sha(fmt(assemble(k))) for batch in BATCH for k in batch})
def path(k):return FOLDER/str(k)/'result.json'
def step(k,live):
    r=assemble(k)
    assert sha(fmt(r))==read(PIN)['cases'][str(k)]
    def fetch(i):
        opt=next(x for x in r['arms'].values() if x['request']==i)
        folder=FOLDER/str(k)/i
        if not r['segments']:
            folder=V4/'roles'/str(k)/'use';origin='r2'
        else:origin='new'
        if live and origin=='new' and not folder.exists():o.call(folder,opt['prompt'],OUTPUT,True,0)
        work,bill=o.call(folder,opt['prompt'],OUTPUT,False,0)
        assert i==bill['request_sha256']
        assert not set(work['source_ids'])-set(evidence(r['input']))
        return dict(work=work,bill=bill,origin=origin)
    refs=sorted({a['request'] for a in r['arms'].values()})
    if live:
        with ThreadPoolExecutor(2) as ex:ans=list(ex.map(fetch,refs))
    else:ans=list(map(fetch,refs))
    r['unique']=dict(zip(refs,ans))
    for a in r['arms'].values():del a['prompt']
    if live:put(path(k),r)
    assert fmt(r)==fmt(read(path(k)))
    print(k,[(a,len(p['selected']),len(p['removed']),p['package'],r['unique'][p['request']]['bill']['count']) for a,p in r['arms'].items()],flush=True)
    return r
def mask(j,live):
    rows={};keys={}
    dest=FOLDER/f'b{j}'
    for k in BATCH[j-1]:
        r=read(path(k))
        for req,z in r['unique'].items():
            keys[req]=[k,[a for a,b in r['arms'].items() if b['request']==req]]
            rows[req]=dict(任务=read(run4.saved(k,'G'))['case'],截至当前的原件与委托及上稿=r['input'],交付=z['work'])
    if live and not (dest/'map.json').exists():
        put(dest/'map.json',{secrets.token_hex(5):req for req in keys})
    m=read(dest/'map.json')
    assert sorted(m.values())==sorted(keys)
    for name,value in [('blind',{c:rows[m[c]] for c in sorted(m)}),('key',{c:keys[m[c]] for c in sorted(m)})]:
        if live:put(dest/(name+'.json'),value)
        assert read(dest/(name+'.json'))==value
if __name__=='__main__':
    arg=sys.argv[1];q=plan()
    if arg=='pin':
        put(PIN,q)
        for batch in BATCH:
            for k in batch:
                a=assemble(k);print(k,a['segments'],[(x,len(p['selected']),len(p['removed']),p['package'],p['request'][:9]) for x,p in a['arms'].items()])
    else:
        assert q==read(PIN)
        j=int(sys.argv[2]);assert 1<=j<=3
        live=arg=='live';assert live or arg=='check'
        if j>1:
            d=FOLDER/f'b{j-1}'
            assert read(d/'gate.json')['proceed'] and read(d/'gate.json')['judge']==digest(d/'judge.json')
        if live:tr.install()
        for k in BATCH[j-1]:step(k,live)
        mask(j,live)
