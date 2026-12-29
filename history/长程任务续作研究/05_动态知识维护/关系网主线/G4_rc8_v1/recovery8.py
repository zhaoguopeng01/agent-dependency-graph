"""Crash injection on archived inputs. No decision release until prefix and files agree."""
from checks8 import *
from release8 import Releases,deliver
from adapt_air import rows,blank
def crash(*args):raise RuntimeError('controlled failure')
def refuses(f):
    try:f()
    except RuntimeError:return
    raise AssertionError('damaged instance reused')
def recovery_obs(fault):
    docs=obj(check_e.E/'data/asof.json')
    active=Observations();completed=0;out=[];retried=False;size=0;seen=[]
    for d in docs:
        while d['utc']>=DATES[completed+1]:
            for p in PROJECT:out.append(active.handover(p,active.targets[p],DATES[completed+1])['sha'])
            active.targets.clear();completed+=1
        seen.append(d)
        if d['id']==fault:
            p,o=topics(d['title'])[0];active.net[p].policy=crash
            refuses(lambda:active.ingest(d))
            assert active.interrupted
            refuses(lambda:active.ingest(d))
            refuses(lambda:active.handover(p,[o],DATES[completed+1]))
            active=Observations.restore(seen,completed)
            size=len(seen)
            assert active.bank.clock==d['utc'] and active.net[p].trace[-1]['event']==fault
            assert not active.ingest(d)
            retried=True
        else:active.ingest(d)
    for p in PROJECT:out.append(active.handover(p,active.targets[p],DATES[-1])['sha'])
    assert retried and out==[r['sha'] for r in obj(OUT/'E.json')['packages']]
    return dict(fault=fault,replayed=size,matching=len(out))
def recovery_air(fault):
    source=list(rows());a=Releases();events=a.receive(iter(source));out=[];prior=blank();retried=False
    while (e:=next(events,None)):
        if e['id']==fault:
            a.net.policy=crash
            refuses(lambda:a.step(e))
            assert a.interrupted
            refuses(lambda:a.packet(e))
            refuses(lambda:a.step(e))
            a,e,patch,events=Releases.restore(iter(source),fault)
            size=len(a.bank.docs)+len(a.bank.alias)
            assert next(reversed(a.bank.docs))==fault and a.bank.clock==e['utc']
            retried=True
        else:patch=a.step(e)
        packet=a.packet(e)
        assert deliver(packet,prior)==patch and prior==a.state
        out.append(packet['sha'])
    assert retried and out==[r['sha'] for r in obj(OUT/'Air.json')['packages']]
    return dict(fault=fault,replayed=size,matching=len(out))
def diff():
    old=ROOT/'before_fix/results'
    assert all(digest(p)==digest(old/p.relative_to(OUT)) for p in (OUT/'air').glob('*.json'))
    assert digest(OUT/'Air.json')==digest(old/'Air.json')
    delta=[]
    for f in sorted((OUT/'e').glob('*.json')):
        now=obj(f);then=obj(old/'e'/f.name)
        assert now['register']==then['register'] and now['packet']['sources']==then['packet']['sources']
        if now!=then:
            delta.append(f.name)
            assert fmt(now).replace('，限原图 90%可信区，平方度','')==fmt(then)
    assert delta==['gw5.json']
    return delta
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable checks')
    d=dict(e=[recovery_obs(i) for i in ('35462','36812')],air=[recovery_air(i) for i in ('F23982','F24337')],changed=diff())
    save('recovery.json',d,'--record' in sys.argv)
    print(d)
