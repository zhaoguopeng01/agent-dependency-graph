"""Record the real R3 stop, explicitly continue only independent Maven groups."""
from blind import *
def failed():
    assert fmt(locked())+'\n'==LOCK.read_text()
    assert read(gate(8))==check(8)
    f=invoke(9,'F',False)
    n=Maintainer('Science')
    for t in (1,2):
        r=read(spot(6+t,'G')/'receipt.json')
        assert n.apply(r['visible'],r['answer'],t)[0]==r['packet']
        n.save(r['writer'],t)
    i=make(inputs()['Science'],3,r['writer']['body'])
    assert {k:v for k,v in i.items() if k!='上一份工作稿'}=={k:v for k,v in f['visible'].items() if k!='上一份工作稿'}
    loc=spot(9,'G')
    prompt=n.prepare(i)
    msg,b=tr.isolated(prompt,FORM,loc/'maintain',True)
    assert b['request_sha256']==sha(fmt(B.request('G',prompt,FORM)))
    assert count(msg)>4096 and b['input']+b['output']<=128000
    assert not any((loc/f).exists() for f in ('use','receipt.json','body.md'))
    return dict(k=9,lock=digest(LOCK),F=digest(spot(9,'F')/'receipt.json'),stop='G维护输出超限，未送达，交付失败',
                G=dict(usage=b,prev=digest(spot(8,'G')/'receipt.json'),raw=digest(loc/'maintain/try1/answer.json'),
                tokens=count(msg),minified=count(json.loads(msg)),proposed=len(json.loads(msg)['items'])))
if __name__=='__main__':
    seal=gate(9).with_name('stop.json')
    if sys.argv[1]=='stop':
        put(seal,failed());print(read(seal));sys.exit()
    assert read(seal)==failed() and sys.argv[1]=='independent'
    assert TASKS[9]==('M1',1)
    tr.install()
    for k in map(int,sys.argv[2:]):
        assert 10<=k<=13
        if k>10:assert read(gate(k-1))==check(k-1)
        with ThreadPoolExecutor(2) as ex:
            jobs=[ex.submit(invoke,k,a,True) for a in ARMS if not (spot(k,a)/'receipt.json').exists()]
            for j in jobs:j.result()
        put(gate(k),check(k))
