"""Two precisely specified off-diagonal cells, triggered by initial R3 disagreement."""
from masked4 import *
W=P/'switch'
def build(earlier):
    newer='G' if earlier=='S' else 'S'
    first=read(saved(7,earlier));second=read(saved(8,earlier));orig=read(saved(9,earlier))
    assert second['prev']==digest(saved(7,earlier)) and orig['prev']==digest(saved(8,earlier))
    assert orig['input']['上一份工作稿']==second['work']['body']
    state=Graph('Science')
    for r in (first,second):
        state.take(r['input'],r['t'])
        state.attach(r['work']['body'],r['work']['source_ids'],r['t'])
    v=orig['input'];refs=orig['refs']
    assert refs==second['work']['source_ids']
    expanded=state.take(v,3)
    assert expanded==direct(v,3,refs,True)
    pkt=(expanded if newer=='G' else direct(v,3,refs,False))[0]
    prompt=final_prompt(v,pkt)
    assert count(dict(本次材料=v,核对附注=pkt))<=16384
    fp=sha(fmt(B.request('G',prompt,OUTPUT)))
    assert fp not in [read(saved(9,a))['request'] for a in ARM]
    return prompt,fp,pkt
def pins2():
    return dict(primary=digest(LOCK),code=digest(P/'switch4.py'),initial=digest(REV/'research.judge.json'),
        purpose='同前稿比较是否误把实现选项提升为资格限制。保持两组主成绩，两个对角回执复用。每个非对角一次。两份前稿不是独立任务。',
        original={str(k)+a:digest(saved(k,a)) for k in (7,8,9) for a in 'SG'},
        request={a:build(a)[1] for a in 'SG'})
def run(earlier,live):
    p,h,pkt=build(earlier)
    dest=W/earlier
    if live:o.call(dest/'use',p,OUTPUT,True,0)
    answer,b=o.call(dest/'use',p,OUTPUT,False,0)
    assert h==b['request_sha256']
    r=read(saved(9,earlier))
    v=dict(earlier=earlier,arm='G' if earlier=='S' else 'S',input=r['input'],packet=pkt,work=answer,bill=b)
    if live:put(dest/'result.json',v)
    assert v==read(dest/'result.json')
    return v
def masked():
    assert read(W/'pin.json')==pins2()
    key=REV/'switch.key.json';q=REV/'switch.json'
    if not key.exists():
        nonce=secrets.token_hex(24)
        put(key,{sha(nonce+e+a)[:10]:[e,a] for e in 'SG' for a in 'SG'})
    m=read(key);d={}
    assert sorted(m.values())==sorted([[e,a] for e in 'SG' for a in 'SG'])
    for c,(e,a) in sorted(m.items()):
        r=read(saved(9,e)) if a==e else run(e,False)
        d[c]=dict(原件委托及旧稿=r['input'],实际交付=r['work'])
    if not q.exists():put(q,d)
    assert read(q)==d
    return m
if __name__=='__main__':
    assert pins()==read(LOCK)
    if sys.argv[1]=='freeze':put(W/'pin.json',pins2());print(digest(W/'pin.json'))
    elif sys.argv[1]=='live':
        assert read(W/'pin.json')==pins2()
        tr.install()
        with ThreadPoolExecutor(2) as pool:
            jobs=[pool.submit(run,a,True) for a in 'SG']
            for j in jobs:print(j.result()['bill']['count'])
        masked()
    else:masked()
