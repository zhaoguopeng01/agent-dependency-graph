from collections import Counter
from local13 import *
from ranking13 import Index13
from network13 import Network13
from test_scope13 import oracle
from checklayout11 import fixture

def rank():
    # Independent historical starts. The signed blank here isolates the arrival
    # ranking only. No identity is trusted and no actual use is requested.
    assert pin(HERE13/'ranking13.py')==(HERE13/'ranking.sha256').read_text().split()[0]
    result=[];cost=[]
    for t in range(2,7):
        n,z=fixture(t)
        g=Network13(n.g,n.d).g
        n=Network13(g,n.d)
        arrivals=[s for s in z.new if s not in g.bank.docs and s not in g.bank.alias]
        require(len(arrivals)==[21,13,15,14,4][t-2],'natural arrivals')
        old=g.frontier();oldwork=g.source_index(limit=99999)
        g.screen_changes(old['ticket'],{s:{} for s in old['sources']},
                         reviewer='simulation',reason='isolate the arrival ranking only')
        before=Index13(g);keys=sorted(g.table)
        route=n.preview_scope([z.db[s] for s in arrivals])
        g.advance(z.epoch,[z.db[s] for s in arrivals],{},{})
        require(set(g.frontier()['sources'])==set(arrivals),'wrong batch')
        post=n.suggest_scope();require(not route['over'] and not route['ticket'] and not route['can_authorize'],'route')
        require(n.suggest_scope(limit=0)['candidates']==[],'over budget')
        require(all(not g.resolve(k,'do')['can_authorize'] for k in keys),'unsigned release')
        postkeys={r['id']:[a[0] for a in r['candidates']] for r in post['candidates']}
        seen={r['id']:[a[0] for a in r['candidates']] for r in route['candidates']}
        for s in arrivals:
            d=z.db[s];r=before.sort(s,d)
            require(seen[s]==r['hybrid'][:5],'post-update leakage')
            result.append(dict(t=t,sid=s,all=keys,lexical=r['lexical'],hybrid=r['hybrid']))
        cost.append(dict(t=t,carry=len(z.new)-len(arrivals),prior=len(old['sources']),prior_index=oldwork['needed'],arrivals=len(arrivals),
                         new_index=g.source_index()['needed'],with_routing=route['needed'],post_different=sum(seen[i]!=postkeys[i] for i in seen)))
    return result,cost
def report():
    ranks,cost=rank()
    from reference13 import labels,audit
    refs=labels()
    def pairs(method,cap):
        return {(r['t'],r['sid'],k) for r in ranks for k in r[method][:cap]}
    allpairs=pairs('all',None)
    require(len(allpairs)==2207 and refs.keys()<=allpairs,'denominator')
    def measures(pred):
        out=dict(count=len(pred),other=len(pred-refs.keys()),by_class={})
        for name in ['change','uncertain','expand']:
            gold={k for k,v in refs.items() if v==name}
            hit=pred&gold
            key=lambda a:len({(t,k) for t,s,k in a})
            out['by_class'][name]=dict(pairs=len(hit),keys=key(hit),total=len(gold),total_keys=key(gold),
                   missing=sorted([list(x) for x in gold-pred]) if name!='expand' else [])
        return out
    score={m+str(c):measures(pairs(m,c)) for c in (3,5) for m in ('lexical','hybrid')}
    tracks=[]
    for r in ranks:
        for k in r['all']:
            v=refs.get((r['t'],r['sid'],k))
            if v:
                tracks.append(dict(t=r['t'],source=r['sid'],key=k,label=v,**{
                    m:r[m].index(k)+1 if k in r[m] else None for m in ('lexical','hybrid')}))
    return dict(oracle=oracle(),ref=audit(),reference_pin=pin(HERE13/'reference13.py'),
                before_ref=fp(ranks),all=measures(allpairs),cost=cost,score=score,tracks=tracks)
if __name__=='__main__':
    d=report()
    for m,v in d['score'].items():
        print(m,v['count'],[a['pairs'] for a in v['by_class'].values()],v['by_class']['change']['keys'])
    for r in d['tracks']:
        if r['label']!='expand':print(*r.values())
