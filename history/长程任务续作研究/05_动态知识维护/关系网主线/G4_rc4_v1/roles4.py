from masked4 import *
W=P/'roles'
K=[15,13,14,2]
CHECK={
'条件能否直接使用':'按委托回答可否直接执行。只问内部技术条件时，不增设对外审批。',
'特定对象能否推进':'核对推进该对象的决定或适用门槛的证据。流程结束、数量汇总、人员权限各只证明本身。全稿含待办保持一致，缺证不把获批当作前提。',
'谁来执行及是否完成':'有明确决定则沿用，另查执行主体及完成情况。只暂停缺依据的那一步。'}
def excerpts(inp):
    out=[]
    for x in inp['截至当前的原件']:
        if x['id'] not in inp['本期新增']:continue
        text=x['text'];head=text.partition('\n')[0]
        if not re.search(r'(?i)\[(?:result|decision)\]|【(?:结果|决议|决定)',head):continue
        if re.search(r'(?i)(re:|fwd:|转发|回复)',head):continue
        for m in re.finditer(r'[^\n]+',text):
            s=m.group()
            if m.start()<=len(head) or len(s.strip())<8:continue
            if s.lstrip().startswith('>'):break
            out.append([x['id'],m.start(),m.end(),s]);break
    return out
def build(k):
    base=read(saved(k,'G'))
    rec,n,p=context(k,'G')
    assert rec['packet']==base['packet'] and rec['input']==base['input']
    pos=excerpts(rec['input'])
    idea=('step','对象前提')
    n.n.begin('authorization_review',base['t'])
    for src,l,r,text in pos:
        assert n.n.get(('source',src))[l:r]==text
        n.n.link(('source',src),idea)
    n.n.put(idea,pos,[i[0] for i in pos]+['TASK'],status='pending',scope='定位，不授权')
    for name,rule in CHECK.items():
        n.n.link(idea,('check',name))
        n.n.put(('check',name),rule,['TASK'],status='pending',scope='待核')
    jobs={c[1]:n.n.record(c)['value'] for c in n.n.children(idea)}
    assert jobs==CHECK
    n.n.commit()
    assert n.n.links_at(len(n.n.trace))==dict(n.n.links)
    pkt=deepcopy(rec['packet'])
    pkt['分开核对']=jobs
    if pos:pkt['本期结果原文位置']=pos
    links=pkt.get('仅供反查，不代表结论改变或来源已证实',[])
    removed=[]
    while count(pkt)>620 and links:removed.append(links.pop())
    assert count(pkt)<=620 and count(dict(本次材料=rec['input'],核对附注=pkt))<=16384
    prompt=final_prompt(rec['input'],pkt)
    return dict(input=rec['input'],packet=pkt,removed=removed,delta=n.n.trace[-1],prompt=prompt,request=sha(fmt(B.request('G',prompt,OUTPUT))))
def role_lock():
    return dict(code=digest(P/'roles4.py'),plan=digest(P/'roles.md'),primary=digest(LOCK),judge=digest(REV/'authority.judge.json'),
          inputs={str(k):[digest(saved(k,'G')),build(k)['request']] for k in K})
def one(k,live):
    obj=build(k);folder=W/str(k)
    msg=obj.pop('prompt')
    if live:o.call(folder/'use',msg,OUTPUT,True,0)
    z,b=o.call(folder/'use',msg,OUTPUT,False,0)
    assert b['request_sha256']==obj['request']
    r=dict(**obj,work=z,bill=b)
    if live:put(folder/'result.json',r)
    assert fmt(r)==fmt(read(folder/'result.json'))
    print(k,b['count'],len(r['removed']),flush=True)
    return r
def masked():
    assert read(W/'pin.json')==role_lock()
    key=REV/'roles.key.json';q=REV/'roles.json'
    if not key.exists():
        nonce=secrets.token_hex(24)
        put(key,{sha(nonce+str(k))[:10]:k for k in K})
    m=read(key);d={}
    assert sorted(m.values())==sorted(K)
    for c,k in sorted(m.items()):
        r=one(k,False)
        d[c]=dict(任务=read(saved(k,'G'))['case'],原件委托及旧稿=r['input'],实际交付=r['work'])
    if not q.exists():put(q,d)
    assert read(q)==d
    return m
if __name__=='__main__':
    assert pins()==read(LOCK)
    if sys.argv[1]=='freeze':
        put(W/'pin.json',role_lock());print(digest(W/'pin.json'))
        for k in K:print(k,count(build(k)['packet']),len(build(k)['removed']),build(k)['packet'].get('本期结果原文位置'))
    elif sys.argv[1]=='live':
        assert role_lock()==read(W/'pin.json')
        tr.install()
        for ks in (K[:2],K[2:]):
            with ThreadPoolExecutor(2) as pool:
                jobs=[pool.submit(one,k,True) for k in ks]
                for j in jobs:j.result()
            for k in ks:one(k,False)
        masked()
    else:masked()
