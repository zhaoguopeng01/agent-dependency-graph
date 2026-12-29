"""Secondary analysis. Counts only, not an independent validation."""
import json
from audit_scope13 import *
from expand13 import Buckets13
def report():
    ranks,primary=rank();by={(r['t'],r['sid']):r for r in ranks}
    sets={m:set() for m in ['objects','pins','groups','lexical_equal','hybrid_equal','top_plus','lexical_pool','hybrid_pool']}
    cost=[];empty=0;groups=0
    for t in range(2,7):
        h,z=fixture(t);n=Network13(h.g,h.d);ix=Buckets13(n.g)
        docs=[z.db[s] for s in z.new if s not in n.g.bank.docs]
        q=n.preview_groups(docs,limit=99999)
        require(not q['coverage'] and not q['ticket'] and not q['can_authorize'],'invalid grant')
        require(not n.preview_groups(docs,limit=q['needed']-1)['text'],'over budget')
        unpack=json.loads(q['text'])
        cost.append(dict(t=t,needed=q['needed'],count=q['count']))
        for s,title,tags in unpack['items']:
            r=by[t,s]
            subjects={tag:[unpack['keys'][i] for i in unpack['groups'][tag]] for tag in tags}
            require(subjects=={k:sorted(v) for k,v in ix.groups(s,z.db[s]).items()},'group drift')
            a={k for tag,v in subjects.items() if tag.startswith('entity:') for k in v}
            b={k for tag,v in subjects.items() if tag.startswith('source:') for k in v}
            c=a|b;size=len(c)
            groups+=len(tags);empty+=int(not c)
            for name,seq in dict(objects=a,pins=b,groups=c,lexical_equal=r['lexical'][:size],
                        hybrid_equal=r['hybrid'][:size],top_plus=c|set(r['hybrid'][:5])).items():
                sets[name].update((t,s,k) for k in seq)
    for m in ('lexical','hybrid'):
        pool=[(r['t'],r['sid'],k) for i in range(100) for r in ranks for k in r[m][i:i+1]]
        sets[m+'_pool']=set(pool[:len(sets['groups'])])
    from reference13 import labels
    ref=labels()
    def measure(pool):
        hits={a:sorted([list(x) for x in pool if ref.get(x)==a]) for a in ['change','uncertain','expand']}
        return dict(count=len(pool),hits={k:len(v) for k,v in hits.items()},unmarked=len(pool-ref.keys()),
           changed_keys=len({(t,k) for t,s,k in hits['change']}),permitted=False,
           misses=[list(p) for p in sorted(ref) if ref[p]!='expand' and p not in pool])
    return dict(cost=cost,empty=empty,groups=groups,methods={m:measure(v) for m,v in sets.items()})
if __name__=='__main__':
    r=report();print(r['cost'],r['empty'])
    for k,v in r['methods'].items():print(k,v['count'],v['hits'],v['changed_keys'])
