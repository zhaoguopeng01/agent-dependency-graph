"""Read placement. No access to extracted proposals, assessments or downstream work."""
from local11 import *
from graph10 import Network10,Guard10
from route10 import make_base
from collections import defaultdict
from copy import deepcopy

def hubs(z,selection):
    # Repeated groups of *several* named entities across arrivals indicate
    # multi-record evidence. Never merge versions or trust an entity match.
    buckets=defaultdict(list)
    for i in selection:
        ids=frozenset(z.ids[i])
        if i in z.now and len(ids)>=2:buckets[ids].append(i)
    return sorted((sorted(v) for k,v in buckets.items() if len(v)>1),
                  key=lambda v:(-len(v),v))

def directory(s,v,j):
    # Full directory by difference. Never abbreviate keys or alter original IDs.
    rest=[(m+1,sorted(u['sources'].keys()-v['sources'].keys()),sorted(set(u['keys'])-set(v['keys'])))
          for m,u in enumerate(s.views) if m!=j]
    return '\n分段 '+str(j+1)+'/'+str(s.parts)+' '+s.stamp[:16]+'。此处未展开 [段,原件编号,登记键] '+fmt(rest)

def placement(s,mode):
    if mode=='original' or s is None or s.parts==1:return s
    require(mode in ('directory','shared','first'),'unknown mode')
    previous=sum(tokens(v['text']) for v in s.views)
    extra=0
    for batch in hubs(s.z,s.sources) if mode!='directory' else ():
        # Each batch is available from one of the ordinary views already.
        # Share across all views or make it discoverable at the first read.
        target=s.views[:1] if mode=='first' else s.views
        marginal=sum(tokens(s.ori[i]) for v in target for i in batch if i not in v['sources'])
        if extra+marginal>previous//8:continue
        if any(tokens(s.z.render({x:y for x,y in s.sources.items() if x in v['sources'] or x in batch}))>16384 for v in target):continue
        for v in target:
            v['sources']={x:y for x,y in s.sources.items() if x in v['sources'] or x in batch}
        extra+=marginal
    keys=list(s.rows)
    for j,v in enumerate(s.views):
        material=make_base(s.z,s.plan,[s.rows[k] for k in keys if k in v['keys']],v['sources'])
        v['text']=material+directory(s,v,j)
    require(s.rebuild()==s.plan['tasks'][0],'source loss')
    s.identity=fp([s.views,s.rows,s.sources,s.stamp,s.plan])
    return s

class Layout11(Network10):
    def prepare(self,z,parts=1,*,mode='shared'):
        return placement(super().prepare(z,parts),mode)

def fixture(t):
    from lifecycle9 import desk,historical
    g,d=historical(t);_,z,_=desk(t)
    return Layout11(Guard10.restore(g.snapshot()),d),z

def frozen():
    result={}
    for t in (2,6):
        n,z=fixture(t)
        modes={m:n.prepare(z,3,mode=m) for m in ('original','directory','first','shared')}
        for s in modes.values():
            for a,b in zip(modes['original'].views,s.views):
                require(all(i in b['sources'] and b['sources'][i]==x for i,x in a['sources'].items()) and a['keys']==b['keys'],'lost material')
        result[str(t)]={k:dict(sha=s.identity,sources=[list(v['sources']) for v in s.views],
                    lengths=[tokens(v['text']) for v in s.views]) for k,s in modes.items()}
    return dict(code=pin(__file__),primary='shared',controls=['original','directory','first'],evidence=result)
if __name__=='__main__':
    z=frozen();write(ROOT/'layouts.lock.json',z)
    for k,r in z['evidence'].items():print(k,[(m,v['lengths']) for m,v in r.items()])
