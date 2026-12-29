from predict5 import *
from grade5 import grade
import subprocess
def ablate():
    # Independent toggles. Trace influence and compare the same subscriptions without composed dependencies.
    rows=[]
    for k in K:
        v,cs,_=load(k);events,sub,before,delta,formula=snapshot(v,cs)
        g,z=compute(v,cs,audit=True)
        assert g==compute(v,cs,'scan')[0]
        allvals=scan({**before,**delta},formula)
        variants={'omit_mixed':{y:[a for a in gs if len(a)==1] if y in CHANNELS else gs for y,gs in formula.items()}}
        no_combo=scan({**before,**delta},variants['omit_mixed'])
        for i,c in enumerate(cs):
            r='review:'+str(i)
            trace=z.trace(r,1)
            assert trace[r][0]==g['rows'][i]['state']
            assert not needs(z.trace(r,0)[r][0])
            rows.append(dict(k=k,key=c['事项'],G=needs(allvals[r]),flat=any(a in delta for a in sub[i]),without_joint=needs(no_combo[r])))
        for event in delta:
            facts_now={**before,**delta,event:before[event]}
            z.apply({event:before[event]})
            assert all(z.value(y)==val for y,val in scan(facts_now,formula).items())
            z.apply({event:delta[event]})
            assert all(z.value(y)==val for y,val in allvals.items())
    return rows
def ensure():
    for cmd in [('audit/diagnose.py',),('second/verify.py',),('coverage/edges_check.py','--require')]:
        subprocess.run([sys.executable,'-B',*cmd],check=True,cwd=HERE,stdout=subprocess.DEVNULL)
    q=lock();assert fmt(q)==fmt(read(HERE/'predict.lock.json'))
    r=grade(q);assert fmt(r)==fmt(read(HERE/'grade.json'))
    for name,d in r['grade'].items():
        v=d['G5'];assert not v['miss']
        if name.startswith('tail'):assert v['extra']<=14
    assert r['grade']['legacy_original']['G5']['must']==19 and r['grade']['legacy_original']['G5']['uncertain']==1
    assert r['grade']['tail_original']['G5']['must']==13
    ab=ablate()
    summary={}
    for period in ('legacy','tail'):
        truth={(x['k'],x['key']):x['original'] in ('应复查','不确定') for x in r['details'] if x['group']==period}
        for name in ('flat','without_joint','G'):
            selected={(x['k'],x['key']) for x in ab if x[name] and (x['k'],x['key']) in truth}
            summary[period+'_'+name]=[len(selected),sum(v and i not in selected for i,v in truth.items()),sum(not truth[y] for y in selected)]
    return dict(inputs={x:digest(HERE/x) for x in ['predict.lock.json','grade.json','second/labels.json','audit/details.json','coverage/edges_check.py','grade5.py','offline5.py']},ablation=summary,comparison=ab,gate='passed')
if __name__=='__main__':
    r=ensure();put(HERE/'offline_gate.json',r)
    print(r['ablation'],digest(HERE/'offline_gate.json'))
