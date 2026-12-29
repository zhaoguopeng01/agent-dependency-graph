"""Post-hoc runtime check. No additional model calls. Do not revise original estimates."""
from compare11 import *
from network11 import Network11
from disagreement11 import states

def report():
    methods,_=extend()
    engine=Network11()
    previous={}
    counts=Counter();typed=[]
    for j in range(3):
        at='0'+str(j+1)
        engine.g.advance(at,[],{},{})
        pred={}
        for k in DOCS:
            parts=source(k)
            replies=[candidate_receipt(parts,methods[q][j][k],q) for q in ('old','new','focus')]
            pred[k],d=merge(parts,replies,2)
            counts['type_conflicts']+=sum(x.get('reason')=='type conflict' for x in d)
            result=engine.extract(k,at,parts,replies,threshold=2)
            require(result['diagnostic']['disputed']==d,'disagreement lost')
            require(not any(e['can_authorize'] for e in result['edges']+d),'unauthorized')
            now=states(result)
            if k in previous:
                then=previous[k]
                items={(x['src'],x['dst']) for x in engine.discrepancy_read(k,16384)['items']}
                changes={x for x in set(then)|set(now) if then.get(x)!=now.get(x)}
                require(changes<=items,'missed delta')
                counts.update(changes=len(changes),captured=len(changes&items))
            previous[k]=now
        typed.append(pred)
        state=engine.checkpoint()
        engine=Network11.restore(state)
        require(engine.checkpoint()==state,'restart')
    return dict(counts=dict(counts),rounds=[score11.score(pred) for pred in typed],stability=score11.stability(typed))
if __name__=='__main__':
    info=report()
    print(info['counts'])
    for stage in ('semantic','reviewable'):
        r=info['stability']['lanes'][stage]
        print(stage,r['sizes'],r['confirmed_each'],r['confirmed_all'],r['mean_pairwise'])
    write(ROOT/'typed_result.json',info)
