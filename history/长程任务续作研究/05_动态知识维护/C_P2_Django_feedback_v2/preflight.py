"""Offline regression of the wrapper against the old native responses, never passed to the supplier."""
from feedback_run import *
def test():
    assert not impossible(BUD-2,1) and impossible(BUD-1,1)
    assert [PACK-n>=0 for n in [16383,16384,16385]]==[True,True,False]
    cases=[]
    for i in [1,2]:
        box=g.read(V1/'inputs'/f'T{i}.json')
        for arm in ARMS:
            home=V1/f'runs/T{i}'/arm
            old=g.read(V1/f'runs/T1/{arm}/result.json')['state'] if i>1 else None
            before=h(old)
            log=[]
            def ask(k,p,schema):
                response=v.readout(home/k)
                val=json.loads(response)if schema else response
                log.append((k,copy.deepcopy(val)))
                return val
            s=native(arm,box,old,ask)
            assert before==h(old)
            q=g.read(home/'result.json')
            if q['state']is not None:assert h(s)==h(q['state'])
            else:assert s['packet']==g.read(V1/'residual_B4.json')['packet']
            assert len(meter(s['archive']))==len(s['archive'])
            z=log[-1][1]
            assert revise(arm,box,old,log,z)==s
            assert h(old)==before
            prompt=offer(arm,box,s,z,meter(s['archive']),0)
            assert str(cost(s['packet']))in prompt
            slim=copy.deepcopy(z)
            if arm=='G3':
                slim['items']=slim['items'][:1]
                r=revise(arm,box,old,log,slim)
                assert len(r['events'])==i and r['prefetch']==s['prefetch'] and not r['fallback']
                slim['items'][0]['context']+=['missing']
                assert revise(arm,box,old,log,slim)['fallback']=='invalid selection'
            else:
                slim['selected']=[];slim['note']=''
                r=revise(arm,box,old,log,slim)
                if arm=='G2':
                    assert r['packet']['docs'] and len(r['details']['events'])==i
                else:assert not r['packet']['docs']
            assert h(old)==before
            cases.append([i,arm,cost(s['packet']),count(prompt)])
    return dict(checked=cases,verified=['boundaries','meter','no parent mutation','native first packet','one revision','G2 auto','G3 fallback'])
if __name__=='__main__':
    save='--freeze'in sys.argv
    result=test()
    if save:assert not RUN.exists()and not LOCK.exists()
    stable(ROOT/'qualification.json',result,save)
    if save:g.put(LOCK,dict(utc=g.utc(),pins=pins()))
    check_lock()
    print('verified',len(result['checked']),sha(LOCK),ARMS)
