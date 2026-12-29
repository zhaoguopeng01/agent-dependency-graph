"""Independent post-lock counterexamples. Use as regression only."""
from check import *
from itertools import product
def probes():
    for key,n in product(['value','rev','lo','hi'],[2**63,-(2**65)]):
        r=dict(id='a',target='x',kind='fact',rev=1,value=4)
        r[key]=n
        yield key+str(n),[dict(ask=['x'],put=[r])]
    # multi-component switch, eligibility and scope intervals including two dormant updates
    f=dict(id='a',kind='fact',value=4,target='x',rev=1)
    rule=dict(id='r',kind='rule',groups=[['p']],target='x',rev=1,lo=2,hi=4)
    proof=dict(id='p',kind='proof',target='x',rev=1,lo=3,hi=3)
    ban=dict(id='b',kind='ban',target='*',rev=1,hi=1)
    for hidden in (False,True):
        yield 'timers'+str(hidden),[dict(put=[f,rule,proof,ban],ask=['x']),dict(put=[dict(f,value=6,rev=2)],ask=['x']),
            dict(ask=['y' if hidden else 'x']),dict(ask=['x']),dict(ask=['x'])]
def exercise(cls):
    report=[]
    for name,steps in probes():
        a=Graph();b=cls();c=Full()
        for t,s in enumerate(steps,1):
            x,details=a.step(s);y,_=c.step(s)
            assert x==y
            try:z,_=b.step(s)
            except OverflowError as e:z=type(e).__name__
            report.append(dict(name=name,t=t,step=s,expected=y,graph=x,table=z,ok=z==y))
        b.db.close()
    return report
if __name__=='__main__':
    if sys.argv[1]=='before':
        r=exercise(Table)
        dump('overflow.json',r)
        print(len(r),sum(not x['ok'] for x in r))
    else:
        from new_table import Table as Fixed
        lock=read('v2.lock.json')
        assert lock['files']=={p:sha(root/p) for p in lock['files']}
        r=exercise(Fixed)
        assert all(x['ok'] for x in r)
        import check
        check.Table=Fixed
        cases=read('cases.json');gold=read('gold.json'); validate(cases,gold)
        rows=check.run(cases,gold)
        assert not rows['errors'] and rows['n']==48
        old={(x['case'],x['t']):x['out'] for i in [1,2]for x in read('v1/batch%d.json'%i)['records']}
        assert all(old[x['case'],x['t']]==x['out'] for x in rows['records'])
        result=dict(regression=r,suite=rows)
        if sys.argv[1]=='after':dump('v2.json',result)
        else:assert read('v2.json')==result
        print('regression',len(r),'full',len(rows['records']),'identical')
