"""Internal read views over one immutable maintenance plan. No agent calls.
Partitions are constructed from links and sizes only. Never accept answer data.
"""
from base10 import *
from route10 import text_for,make_base
from collections import Counter
from copy import deepcopy

class Segments:
    def __init__(self,z,g,p,parts=1):
        require(type(parts) is int and parts>=1,'bad count')
        require(len(p['tasks'])==1,'no material')
        self.z=z
        self.sources=deepcopy(p['sources'])
        self.rows={k:deepcopy(text_for(z,k,g.table[k],g.rules)) for k in p['keys']}
        self.ids=list(self.sources)
        self.ori={i:z.render({i:ns}) for i,ns in self.sources.items()}
        self.hashes={i:fp([z.db[i],self.sources[i]]) for i in self.ids}
        self.stamp=fp([p['tasks'][0],self.hashes,z.epoch])
        self.plan=deepcopy(p)
        self.parts=min(parts,max(1,len(self.ids)))
        self.views=[]
        self.directory=''
        ids=set(self.ids)
        groups=[set() for _ in range(self.parts)]
        keys=[set() for _ in groups]
        # One shared copy per view for popular sources, and small arrival batches.
        incoming=ids&set(z.new)
        degree=Counter(s for i in incoming for s in (ids&z.cites[i]))
        weights={i:tokens(s) for i,s in self.ori.items()}
        common={s for s,c in degree.items() if c>=2}
        if sum(weights[i] for i in incoming)<=sum(weights.values())//4:common|=incoming
        # Keep directly cited sources beside a new record. Old documents are
        # addressed by prior claim pointers, not by a recursive citation flood.
        for b in groups:b.update(common)
        extra=(set().union(*(z.cites[i] for i in (common&incoming)))&ids)-common
        for b in groups:b.update(extra)
        def size(b):return sum(weights[i] for i in b)
        order=sorted(ids-common-extra,key=lambda i:(i not in incoming,-weights[i],i))
        for i in order:
            bundle={i}|(ids&z.cites[i] if i in incoming else set())
            if any(bundle<=b for b in groups):continue
            j=min(range(len(groups)),key=lambda j:(size(groups[j]|bundle)+size(bundle-groups[j]),j))
            groups[j].update(bundle)
        load=list(map(size,groups))
        for k in self.rows:
            pins=ids&g.table[k]['pins'].keys()
            j=min(range(len(groups)),key=lambda j:(load[j]+2*size(pins-groups[j]),j))
            load[j]+=tokens(fmt(self.rows[k]))+size(pins-groups[j])
            groups[j].update(pins);keys[j].add(k)
        if self.parts>1:
            # Each slot maps keys and raw source identifiers to a view for hydration.
            self.directory='\n分段索引 '+self.stamp[:16]+' [原件编号,登记键] '+fmt([
              [sorted(b),sorted(k)] for b,k in zip(groups,keys)])
        for j,(b,k) in enumerate(zip(groups,keys),1):
            shown={i:ns for i,ns in self.sources.items() if i in b}
            rows=[r for name,r in self.rows.items() if name in k]
            body=make_base(z,p,rows,shown)+self.directory
            if self.parts>1:body+='\n当前分段 '+str(j)+'。其他分段未展开。'
            self.views.append(dict(text=body,sources=shown,keys=sorted(k)))
        require(self.rebuild()==p['tasks'][0],'partition loss')
        if self.parts>1 and sum(tokens(v['text']) for v in self.views)>=self.parts*tokens(p['tasks'][0]):
            self.__init__(z,g,p,1)
            self.fallback=True
        else:self.fallback=False

    def check(self,i):
        require(fp([self.z.db[i],self.sources[i]])==self.hashes[i],'original changed')

    def expand(self,stamp,ids=(),keys=(),limit=OPEN):
        require(stamp==self.stamp and type(limit) is int and limit>=0,'stale view or bad limit')
        require(set(ids)<=self.sources.keys() and set(keys)<=self.rows.keys(),'unknown pointer')
        for i in ids:self.check(i)
        text=(fmt([self.rows[k] for k in sorted(set(keys))])+'\n' if keys else '')+self.z.render(
              {i:self.sources[i] for i in sorted(set(ids))})
        n=tokens(text)
        if n>limit:return dict(text='',tokens=0,pending=True,needed=n)
        return dict(text=text,tokens=n,pending=False,needed=n)

    def rebuild(self):
        src={};rows={}
        for v in self.views:
            src.update(v['sources'])
            rows.update({k:self.rows[k] for k in v['keys']})
            require(all(self.ori[i] in v['text'] for i in v['sources']),'excerpt lost')
            require(all(fmt(self.rows[k]) in v['text'] for k in v['keys']),'row lost')
        for i in src:self.check(i)
        return make_base(self.z,self.plan,[rows[k] for k in self.rows],{i:src[i] for i in self.ids})
