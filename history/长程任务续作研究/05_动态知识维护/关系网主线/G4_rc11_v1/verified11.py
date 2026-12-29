"""Joint component checks using archived descriptions. No application to a real task."""
from compare11 import *
from network11 import Network11
from checklayout11 import fixture,answers,evaluate
from disagreement11 import states
from state_s import anchors
from graph10 import Guard10
from collections import Counter

def verify_layout():
    out={}
    layouts=read(ROOT/'layout_result.json')
    claims=read(ROOT/'pincheck.json')
    for t in (2,6):
        info=layouts[str(t)]
        n,z=fixture(t)
        engine=Network11(n.g,n.d);s=engine.prepare(z,3);pages=answers(t)
        m=evaluate(engine,s,pages,set(info['required']))
        base=read(P10/'joint_result.json')[str(t)]
        m.update(vs_full=round(100*(1-m['total']/base['old']),2),vs_rc10=round(100*(1-m['total']/base['totals']['independent_review']),2))
        require(m==info['modes']['first'],'default drift')
        job=engine.review_read(s,pages)
        require(not job['unresolved'] and job['tokens']==m['cold'],'default packet')
        restored=[]
        drops=set(info['modes']['original']['held'])-set(m['held'])
        for v,rows in zip(s.views,pages):
            for row in rows:
                if row['key'] in drops:
                    ids,err=anchors(row['evidence'],z)
                    require(not err and all(v['sources'][i] is None for i in ids),'incomplete source')
                    require(fp(row)[:8] in claims[str(t)]['claims'],'unverified claim')
                    restored.append(row['key'])
        require(set(restored)==drops,'partial reading')
        held=engine.commit_pending(s,pages)['held']
        require(held==job['held'] and set(held)<=engine.g.pending.keys(),'bypass')
        keys={r['key'].strip() for r in sum(pages,[])}
        snapshot=engine.checkpoint()
        after=Network11.restore(snapshot)
        require(after.checkpoint()==snapshot,'checkpoint drift')
        out[str(t)]=dict(dropped=restored,held=len(held),
            states=dict(Counter(engine.g.table[k]['state'] for k in keys)),
            newly_eligible=sorted(k for k in drops if engine.g.table[k]['state']=='valid'))
    return out

def comparisons():
    methods,_=extend();out={}
    for m,runs in methods.items():
        n=Network11()
        previous={};delta=Counter()
        for j,group in enumerate(runs):
            at='0'+str(j+1);n.g.advance(at,[],{},{})
            for k in DOCS:
                parts=source(k)
                # This is the already-voted direction-only candidate set. The
                # new runtime majority test is in typed11, without changing this control.
                receipts=[candidate_receipt(parts,group[k],m)]
                result=n.extract(k,at,parts,receipts)
                require(not any(e['can_authorize'] for e in result['edges']),'authority')
                now=states(result)
                if k in previous:
                    then=previous[k];keys=set(then)|set(now)
                    pending={(x['src'],x['dst']) for x in n.outstanding[k]['drift']['queue']}
                    changed={x for x in keys if then.get(x)!=now.get(x)}
                    require(changed<=pending,'missed drift')
                    delta.update(add=len(now.keys()-then.keys()),drop=len(then.keys()-now.keys()),
                        retag=len(changed&now.keys()&then.keys()),detected=len(changed&pending))
                previous[k]=now
            totals=read(ROOT/'compare_result.json')[m]['rounds'][j]['lanes']['reviewable']
            require(sum(len(x) for x in previous.values())==totals['directions'],'review tier mismatch')
            snap=n.checkpoint();n=Network11.restore(snap)
            require(n.checkpoint()==snap,'cold drift')
        reads=[n.discrepancy_read(k) for k in DOCS]
        require(not n.g.table and not any(r['can_authorize'] for r in reads),'promoted')
        out[m]=dict(delta,unique_pending=sum(r['count'] for r in reads),index_only_tokens=sum(r['needed'] for r in reads))
    return out

def measure():return dict(maintenance=verify_layout(),extraction=comparisons())
if __name__=='__main__':
    a=measure();print(a)
    write(ROOT/'integrated_result.json',a)
