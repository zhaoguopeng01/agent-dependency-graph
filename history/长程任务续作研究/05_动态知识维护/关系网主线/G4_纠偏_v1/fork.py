"""Single crossover; do not edit the two observed initial deliveries."""
from blind import *
import repair
W=ROOT/'carry'
def previous():
    x=read(repair.ROOT2/'1/result.json')
    v=x['unique'][x['hashes']['L']]['writer']['body']
    return v
def build(k):
    assert k in (2,3)
    actual=read(spot(k,'G')/'receipt.json')['visible']
    assert actual['上一份工作稿']==read(spot(1,'G')/'receipt.json')['writer']['body']
    new=dict(actual,上一份工作稿=previous())
    pairs,trace=repair.projection(new)
    assert fmt(trace)==fmt(repair.build(k)[1]) and pairs
    out={}
    for a,prompt in repair.build(k)[0].items():
        pack=json.loads(prompt[len(WRITE)+1:])
        assert pack['本次材料']==actual
        pack['本次材料']=new
        out[a]=WRITE+'\n'+fmt(pack)
        assert count(pack)<=16384 and out[a]!=prompt
    return out
def lock():
    return dict(code=digest(ROOT/'fork.py'),aim=digest(ROOT/'fork_plan.md'),base=digest(repair.ROOT2/'lock.json'),
                earlier=digest(ROOT/'review/repair-judge.json'),fixed=sha(previous()),
                calls={str(k):{a:sha(p) for a,p in build(k).items()} for k in (2,3)})
def one(k,a,live):
    prompt=build(k)[a]
    loc=W/(str(k)+a)
    output,bill=call(loc,prompt,OUTPUT,live,0)
    x=dict(k=k,method=a,writer=output,bill=bill,previous=sha(previous()))
    if live:put(loc/'result.json',x)
    else:assert x==read(loc/'result.json')
    print(k,a,bill['count'],flush=True)
    return x
def entries():
    assert read(W/'pin.json')==lock()
    return [one(k,a,False) for k,a in ((2,'P'),(2,'L'),(3,'L'),(3,'P'))]
def review():
    directory=ROOT/'review';mask=directory/'carry-mapping.json';path=directory/'carry-blind.json'
    xs=entries()
    if not mask.exists():
        salt=secrets.token_hex(32)
        put(mask,{sha(salt+str(i))[:10]:[x['k'],x['method']] for i,x in enumerate(xs)})
    table=read(mask)
    assert sorted(table.values())==[[2,'L'],[2,'P'],[3,'L'],[3,'P']]
    data={}
    for alias,(k,a) in sorted(table.items()):
        raw=read(spot(k,'G')/'receipt.json')
        v=dict(raw['visible'],上一份工作稿=previous())
        row=next(x for x in xs if x['method']==a and x['k']==k)
        data[alias]=dict(任务=raw['id'],期次=2,可见委托原件及本组上期稿=v,实际提交=row['writer'])
    if path.exists():assert data==read(path)
    else:put(path,data)
if __name__=='__main__':
    assert repair.pins()==read(repair.ROOT2/'lock.json') and fmt(locked())+'\n'==LOCK.read_text()
    if sys.argv[1]=='pin':put(W/'pin.json',lock());print(digest(W/'pin.json'))
    elif sys.argv[1]=='live':
        assert read(W/'pin.json')==lock()
        tr.install()
        for k,arms in [(2,'PL'),(3,'LP')]:
            with ThreadPoolExecutor(2) as ex:
                jobs=[ex.submit(one,k,a,True) for a in arms]
                for j in jobs:j.result()
            for a in arms:one(k,a,False)
        review()
    else:review()
