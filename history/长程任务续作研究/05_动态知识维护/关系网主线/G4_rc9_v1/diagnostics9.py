"""Controlled obligations and genuine prefix checks. Never consumed by live9."""
from revision9 import *
from flat9 import Flat9
from collections import Counter

def scale(n):
    """No model calls. Scale unrelated records while keeping changed evidence fixed."""
    def doc(i,date,body):
        return dict(id=i,utc=date+'T18:00:00Z',title='history',body=body)
    def rec(i,k,requires=(),state='valid'):
        return dict(key=k,text=k+' statement',state=state,scope='project',use='activity',evidence=[i+':1'],requires=list(requires))
    first='2024-01-01';second='2024-01-02'
    docs=[doc(str(10000+i),first,'observed '+str(i)) for i in range(n)]
    a=Desk(1,docs,[r['id'] for r in docs],first,{},'Update results')
    initial=[rec('10000','evidence'),rec('10001','source B'),rec('10002','alternative'),
             rec('10003','conclusion',[['evidence','source B']]),
             rec('10004','derived',[['conclusion']]),
             rec('10005','retained',[['evidence','source B'],['alternative']])]
    initial.extend(rec(str(10000+i),'other-'+str(i)) for i in range(6,n))
    g=Graph9();f=Flat9()
    x=dict(changes=initial)
    ingest(g,a,x,dict.fromkeys(a.new))
    f.advance(a,x,dict.fromkeys(a.new))
    require(f.table==g.table,'starting table mismatch')
    repeats=[g.resolve('derived','handover') for _ in range(4)]
    require([r['hit'] for r in repeats]==[False,False,True,True],'cache policy')
    require(not g.resolve('derived','audit')['hit'],'purpose crossover')
    z=Desk(2,docs+[doc('90000',second,'withdrawal of 10000')],['90000'],second,{},'Update results')
    p=plan(z,g);no=plan(z,g,False)
    delta=dict(changes=[rec('90000','evidence',state='revoked')])
    up,_=ingest(g,z,delta,{'90000':None})
    f.advance(z,delta,{'90000':None})
    require(g.resolve('derived','handover')['state']=='pending','stale answer')
    require(g.resolve('retained','handover')['support']==['alternative'],'lost alternative')
    req={'conclusion','derived'}
    invalid={k for k,r in g.table.items() if r['state']=='pending'}
    require(req==invalid and len(up['evaluated'])==4,'false change or miss')
    require(all(g.table[k]['state']=='valid' for k in g.table.keys()-req-{'evidence'}),'collateral harm')
    return dict(total=n,evaluated=up['evaluated'],before_model=p['keys'],without_edges=no['keys'],held=sorted(invalid),
                stale_flat=[k for k in sorted(req) if f.table[k]['state']=='valid'],preserved=n-3,hits=g.stats['hits'],
                invalidations=g.stats['invalidated'],input=tokens(p['tasks'][0]))
def dependent_history():
    g,d=historical(7);z,a,_=desk(6)
    # Historical G file binding only up to T5 for T6 requests.
    _,d=historical(6)
    result={}
    for task in ['AT2024hfr 观测撤回依据','AT2024hhs 质心和近核测量','核查 AT2024hfs 波段']:
        packets=[]
        for n in [2048,4096,8192]:
            out=d.lookup(a,g.table,g.rules,[],task,limit=n,resolve=g.resolve)
            require(tokens(out['packet'])<=n,'query overflow')
            packets.append(dict(keys=out['keys'],volume=out['tokens'],limit=n,hits=out['hits'],sha=sha(out['packet'])))
        result[task]=packets
    require(len({r[1]['sha'] for r in result.values()})==3,'query collapse')
    return result
def check_flat():
    f=Flat9();d=Delivery9();out=[]
    for t in range(1,7):
        z,a,_=desk(t)
        p=f.plan(a)
        reply=f.advance(z,*accepted(t))
        entry=dict(t=t,selected=len(p['keys']),input=tokens(p['prompt']),items=len(f.table),state=Counter(r['state'] for r in f.table.values()))
        if read(stage(t)/'G/handoff.json')['opening']:
            packet=d.query(a,f.table,{},set(reply['changed']),a.words)
            entry['packet']=packet['tokens'];entry['digest']=sha(packet['packet'])
        out.append(entry)
        d.bind(tag(t),history(t+1,'G')[tag(t)],f.table)
    return out
def run():
    result=dict(scale=[scale(n) for n in (32,256,2048)],multipurpose=dependent_history(),flat=check_flat(),
             candidates=[candidates(t) for t in range(1,7)],tables=[improve(t) for t in (2,6) if (HERE/'sol'/tag(t)/'opening.json').exists()])
    return result
if __name__=='__main__':print(fmt(run()))
