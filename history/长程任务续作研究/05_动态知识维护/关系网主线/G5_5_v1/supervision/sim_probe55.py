"""Independent replay on simulated labels. No wiring into G55, no model or client."""
import sys,random,ast
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe55 import *
SIM=PRODUCT/'simulation'
sys.path.insert(0,str(SIM))
def imports(f):
    mod=ast.parse(f.read_text())
    ans=[]
    for node in ast.walk(mod):
        if isinstance(node,ast.ImportFrom):ans.append(node.module)
        elif isinstance(node,ast.Import):ans.extend(alias.name for alias in node.names)
    return set(ans)
def isolation():
    prod=[PRODUCT/x for x in ('g55.py','semantic55.py')]
    sim=[SIM/x for x in ('simulation.py','run.py')]
    for f in prod:
        insist(not {'simulation','run','Board','Cache'} & imports(f),'simulation import into '+str(f))
        insist('simulation.py' not in f.read_text(),'simulation by path')
    for f in sim:
        insist(not {'g55','g54','semantic55','subprocess','socket','openai'} & imports(f),'runtime import from '+str(f))
    with series() as t:
        g=t.g;start(g);g.write(W,TXT,uses=[use(A)]);g.prepare_review(S)
        insist('simulation' not in sys.modules and 'run' not in sys.modules,'runtime simulation loaded')
        nonauth(g)
    return {'products':len(prod),'simulated_modules':len(sim)}
def board_checks():
    from simulation import Board
    b=Board()
    v=dict(scope='lab1',purpose='internal',reader='one',permission=True,rule=1,constraints='beta',
           notices=[],window='current',drafts={'d':'01'},facts={k:dict(visible=True,valid=True,purpose='internal',rev='v1') for k in 'abcd'})
    b.publish(1,v)
    first=('d','01','one','internal','X',[['a','c'],['b','c']])
    i=b.add(*first);j=b.add('d','01','two','internal','Y',[['d']])
    k=b.request(i)
    insist(not b.finish(k,'model') and not b.finish(k,'writer'),'untrusted closure')
    insist(b.finish(k,'owner-fixture') and b.current(i) and not b.current(j),'incorrect closure')
    insist(i==b.add(*first) and b.request(i) is None,'unchanged duplicated review')
    insist(b.finish(b.request(j),'registered-fixture'),'second')
    v['facts']['a']['visible']=False;b.publish(2,v)
    insist(not b.current(i) and b.current(j),'loss not selective')
    newer=b.request(i)
    insist(newer['check']['live']==[['b','c']] and 'a' not in newer['check']['read'],'wrong backup')
    b=Board.load(*b.save())
    insist(not b.finish(newer,'owner-fixture'),'restored ticket accepted')
    insist(b.finish(b.request(i),'owner-fixture'),'review after restore')
    v['facts']['c']['valid']=False;b.publish(3,v)
    insist(not b.current(i) and not b.finish(b.request(i),'owner-fixture') and b.current(j),'shared loss')
    v['permission']=False;b.publish(4,v)
    insist(not b.current(j) and b.inspect(j)==dict(status='blocked',read=[]),'revoked leak')
    return {'stages':4,'primary_to_alternative_then_no_support':True,'independent_item':True}
def cache_check():
    from simulation import Cache,event
    rng=random.Random(358)
    cache=Cache('decision');full=Cache('full')
    docs={'east':'73','west':'73','source':'east','notes':'long lines\n'*970}
    n=0;counts={};actions=set();previous=None;hits=0
    for i in range(104):
        n+=1 if i%13!=10 else 3
        if i%8==1:docs['source']='west' if docs['source']=='east' else 'east'
        elif i%8==4:docs[docs['source']]=str(rng.choice([45,71,84,98]))
        elif i%8==7:docs['notes']='other '+str(i)
        current={**docs}
        if i%19==5:current['extra']='no previous edge'
        if i%29==13:cache=Cache.load('decision',*cache.save())
        e=event(n,'test',current,purpose='internal' if i%23<9 else 'lab',rule=str(i//12),
                grant=i%17!=7,acl=str(i//16),version={'east':i//22})
        seen={} if i%7==0 else None
        a=full.step(e);b=cache.step(e,seen)
        counts[b['status']]=counts.get(b['status'],0)+1
        for key in ('status','value','proof','unexamined'):
            insist(a.get(key)==b.get(key),str((n,key,'full and cached differ')))
        if not e['grant']:
            insist(not b['body'] and not b['proof'] and b.get('value') is None,'revoked cache used')
        else:
            if previous is not None and n!=previous+1:insist(b['body']==current,'cache survived gap')
            if 'extra' in current:insist(b['status']=='pending-new-source','new file silently dropped')
            else:
                acts=b['value']['action'];actions.update(acts)
                expected='allow' if int(current[current['source']])>=78 else 'hold'
                insist(acts==[expected] and set(b['proof'])=={'source',current['source']},'wrong decision/source')
        previous=n
        hits+=int(cache.meter['hits']>0)
    insist(hits and actions=={'hold','allow'},'no real exercise of both decisions/reuse')
    return {'calls_per_mode':104,'statuses':counts,'both_actions':True}
CASES_SIM=[isolation,board_checks,cache_check]
if __name__=='__main__':setup();stamp(CASES_SIM)
