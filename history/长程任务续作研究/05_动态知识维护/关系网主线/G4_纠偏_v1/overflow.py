"""For Maven terminal stages only. No repair for semantic errors or answer shopping.
Apply exactly the locked R3 bounded maintenance protocol once if a primary reply cannot be delivered.
"""
from bounded import *
def stopped(k):return gate(k).with_name('stop.json')
def shortdir(k):return gate(k).with_name('bounded')
def stop(k):
    assert 13<=k<=15 and fmt(locked())+'\n'==LOCK.read_text()
    case,i=TASKS[k-1];x=inputs()[case];n=Maintainer(case);v=x['initial'];prev=''
    for t in range(1,i):
        j=stepnum(case,t)
        assert read(gate(j))==check(j)
        r=read(spot(j,'G')/'receipt.json')
        n.apply(r['visible'],r['answer'],t)
        n.save(r['writer'],t);v=r['writer']['body'];prev=digest(spot(j,'G')/'receipt.json')
    f=invoke(k,'F',False)
    a=make(x,i,v)
    assert dict(f['visible'],上一份工作稿=v)==a
    folder=spot(k,'G');prompt=n.prepare(a)
    msg,b=tr.isolated(prompt,FORM,folder/'maintain',True)
    assert b['request_sha256']==sha(fmt(B.request('G',prompt,FORM)))
    assert count(msg)>4096 and b['input']+b['output']<=128000
    assert not any((folder/f).exists() for f in ('use','receipt.json','body.md'))
    return dict(k=k,lock=digest(LOCK),F=digest(spot(k,'F')/'receipt.json'),stop='G维护输出超限，未送达，交付失败',
                G=dict(usage=b,prev=prev,raw=digest(folder/'maintain/try1/answer.json'),
                tokens=count(msg),minified=count(json.loads(msg)),proposed=len(json.loads(msg)['items'])))
def bounded_alt(k,live):
    assert pin()==read(NEW/'pin.json') and stop(k)==read(stopped(k))
    marker=shortdir(k)/'pin.json'
    obj=dict(code=digest(ROOT/'overflow.py'),base=digest(NEW/'pin.json'),stop=digest(stopped(k)))
    if live:put(marker,obj)
    else:assert read(marker)==obj
    def place(j,a):return shortdir(k) if j==k and a=='G' else spot(j,a)
    f=FunctionType(invoke.__code__,dict(invoke.__globals__,spot=place,Maintainer=Short))
    return f(k,'G',live)
def blind_maven(label,ks):
    if not any(stopped(k).exists() for k in ks):return blind(ks,label)
    table={}
    for k in ks:
        if stopped(k).exists():
            table[k,'compact']=bounded_alt(k,False)
        else:
            assert read(gate(k))==check(k)
            table[k,'G']=read(spot(k,'G')/'receipt.json')
        table[k,'F']=read(spot(k,'F')/'receipt.json')
    key=ROOT/'review'/(label+'-mapping.json');p=ROOT/'review'/(label+'-blind.json')
    if not key.exists():
        salt=secrets.token_hex(32)
        put(key,{sha(salt+str(k)+a)[:10]:[k,a] for k,a in table})
    mask=read(key)
    assert sorted(tuple(y) for y in mask.values())==sorted(table)
    out={}
    for code,pair in sorted(mask.items()):
        r=table[tuple(pair)]
        out[code]=dict(任务=r['id'],期次=r['t'],可见委托原件及本组上期稿=r['visible'],实际提交=r['writer'])
    if p.exists():assert read(p)==out
    else:put(p,out)
if __name__=='__main__':
    op=sys.argv[1]
    if op=='blind':
        blind_maven('parent',range(10,14)) if sys.argv[2]=='parent' else blind_maven('remaining',[14,15])
        sys.exit()
    for k in map(int,sys.argv[2:]):
        if op=='stop':put(stopped(k),stop(k));print(read(stopped(k))['G']['tokens'])
        if op=='bounded':
            tr.install();bounded_alt(k,True);bounded_alt(k,False)
        if op=='independent':
            assert fmt(locked())+'\n'==LOCK.read_text()
            assert k in (14,15) and TASKS[k-1][1]==1
            if stopped(k-1).exists():bounded_alt(k-1,False)
            else:assert read(gate(k-1))==check(k-1)
            tr.install()
            with ThreadPoolExecutor(2) as ex:
                jobs=[ex.submit(invoke,k,a,True) for a in ARMS if not (spot(k,a)/'receipt.json').exists()]
                for j in jobs:j.result()
            put(gate(k),check(k))
