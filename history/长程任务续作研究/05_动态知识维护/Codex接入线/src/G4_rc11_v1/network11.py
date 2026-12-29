"""G4-rc11. All access checks and application transactions inherit rc10.
No transport, proposals, labels, case IDs or scoring in the runtime."""
from plan11 import Layout11,hubs,directory
from route10 import make_base
from graph10 import Network10,alignment,bound_receipt
from base10 import require,fp,OPEN
from selective11 import review_read
from structure11 import suggest
from retrieval_s import body,names,refs
from library_s import _numbered
from copy import deepcopy
from collections import defaultdict, Counter
from unicodedata import normalize

def verify_material(z,prior=None):
    # Fingerprinting the original alone does not attest a separate display cache.
    require(z.db.keys()==z.raw.keys()==z.ids.keys()==z.cites.keys(),'derived index gap')
    checked={}
    for k,d in z.db.items():
        # Snapshot only immutable values. Never trust a mutable Shelf object
        # or a document ID as proof of equality.
        now=(d['utc'],d['title'],d['body'],z.s._header[k],tuple(z.s._lines[k]),
             z.raw[k],frozenset(z.ids[k]),frozenset(z.cites[k]))
        checked[k]=now
        if prior is not None and prior.get(k)==now:
            continue
        canonical=_numbered(f"[{k}] {d['utc']} {d['title']}",d['body'].splitlines())
        require(canonical==z.s.render(k)==z.raw[k],'drift in rendered evidence')
        require(z.ids[k]==names(body(d)) and z.cites[k]==refs(d['body'],z.db)-{k},'source indexing drift')
    require(z.alias==set().union(*(z.ids[i] for i in z.new)) and
            z.links==set().union(*(z.cites[i] for i in z.new)),'arrival index drift')
    return checked

def candidate_receipt(parts,edges,method):
    # Bind even before parallel workers can return a result from a previous version.
    return dict(source=fp(parts),method=method,edges=deepcopy(edges),stamp=fp([parts,method,edges]))

def merge(parts,receipts,threshold):
    require(type(threshold) is int and 1<=threshold<=len(receipts),'invalid vote count')
    methods=set();pool=defaultdict(list)
    by_key={k for k,_,_ in parts}
    require(len(by_key)==len(parts),'nonunique key')
    for obj in receipts:
        require(obj==candidate_receipt(parts,obj['edges'],obj['method']),'stale extraction')
        require(isinstance(obj['method'],str),'method name')
        token=' '.join(normalize('NFKC',obj['method']).split()).casefold()
        require(token and token not in methods,'duplicate extraction')
        methods.add(token)
        seen=set()
        for e in obj['edges']:
            a=e['src'];b=e['dst']
            require(a!=b and a in by_key and b in by_key and (a,b) not in seen,'invalid direction')
            require(set(e)=={'kind','basis','src','dst'} and e['basis'].strip() and
                    e['kind'] in ('范围','支撑','操作前提','指代'),'bad relation')
            pool[a,b].append(e);seen.add((a,b))
    eligible=[];disputed=[]
    for (a,b),vs in sorted(pool.items()):
        if len(vs)<threshold:
            disputed.append(dict(src=a,dst=b,count=len(vs),can_authorize=False));continue
        counts=Counter(x['kind'] for x in vs)
        top=max(counts.values())
        names=sorted(k for k,c in counts.items() if c==top)
        if top<threshold or len(names)>1:
            disputed.append(dict(src=a,dst=b,count=len(vs),can_authorize=False,
                                 reason='type conflict',votes=dict(sorted(counts.items()))))
            continue
        chosen=min((x for x in vs if x['kind']==names[0]),key=lambda x:x['basis'])
        eligible.append(deepcopy(chosen))
    return eligible,disputed

class Network11(Layout11):
    def prepare(self,z,parts=1,*,mode='first'):
        self._verified=verify_material(z,getattr(self,'_verified',None))
        if parts>1 and mode in ('first','shared','directory') and (mode=='directory' or not hubs(z,z.new)):
            # No shared arrivals: omit tokenizing all views to set a zero-use
            # duplication allowance. Reconstruct the same frozen directory.
            s=Network10.prepare(self,z,parts)
            if s is None or s.parts==1:return s
            for i,v in enumerate(s.views):
                v['text']=make_base(z,s.plan,[s.rows[k] for k in s.rows if k in v['keys']],
                                    v['sources'])+directory(s,v,i)
            require(s.rebuild()==s.plan['tasks'][0],'material loss')
            s.identity=fp([s.views,s.rows,s.sources,s.stamp,s.plan])
            return s
        return super().prepare(z,parts,mode=mode)
    def check(self,s):
        self._verified=verify_material(s.z,getattr(self,'_verified',None))
        super().check(s)
        require(s.rebuild()==s.plan['tasks'][0],'lost evidence')
    def tick(self,z):
        self._verified=verify_material(z,getattr(self,'_verified',None))
        return super().tick(z)
    def review_read(self,s,pages,limit=OPEN):
        return review_read(self,s,pages,limit)
    def extract(self,name,at,parts,receipts,*,threshold=1,bindings=None):
        """The graph can consume a single extraction or an explicitly costed panel.
        Structural-only directions are separate suggestions, not semantic votes."""
        parts=list(parts)
        eligible,disputed=merge(parts,receipts,threshold)
        cb=bound_receipt([tuple(i[:3]) for i in alignment(parts)],eligible)
        method=fp([sorted(r['method'] for r in receipts),threshold])
        result=self.observe(name,at,parts,cb,method,bindings)
        seen={(e['src'],e['dst']) for e in result['edges']}
        suggestions=[dict(e,can_authorize=False) for e in suggest(parts) if (e['src'],e['dst']) not in seen]
        audit=dict(stamp=result['stamp'],disputed=disputed,suggestions=suggestions,
                   receipts=sorted(r['stamp'] for r in receipts),threshold=threshold)
        self.outstanding[name]['diagnostic']=deepcopy(audit)
        return dict(result,diagnostic=audit)
    def checkpoint(self):
        state=super().checkpoint()['data']
        data=dict(version='G4-rc11',base=state)
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,checkpoint):
        data=checkpoint['data']
        require(data['version']=='G4-rc11' and fp(data)==checkpoint['sha'],'damaged rc11 checkpoint')
        state=data['base']
        return super().restore(dict(data=state,sha=fp(state)))

    def observe(self,name,at,parts,semantic=None,extractor='none',bindings=None):
        parts=list(parts)
        before=self.outstanding.get(name)
        result=super().observe(name,at,parts,semantic,extractor,bindings)
        from disagreement11 import update
        drift,retired=update(before,parts,result,bindings or {},name,len(self.log))
        self.outstanding[name]['drift']=drift
        for item in retired:
            self.backlog[fp([name,item,result['stamp']])]=dict(name=name,reason='version changed',
                  unresolved=item,can_authorize=False,old=before['new'],new=result['stamp'])
        return result

    def record_review(self,name,ticket,reviewer,reason):
        """Clear an examined discrepancy. No authority to change an active fact."""
        diag=self.outstanding[name]['drift']
        queued={x['ticket']:x for x in diag['queue']}
        require(ticket in queued and reviewer.strip() and reason.strip(),'stale decision')
        require(ticket not in self.closed,'replayed ticket')
        diag['queue'].remove(queued[ticket])
        self.closed[ticket]=dict(item=queued[ticket],reviewer=reviewer,reason=reason,
                                 at=self.drafts[name]['stamp'],can_authorize=False)

    def discrepancy_read(self,name,limit=4096):
        from disagreement11 import read_deltas
        return read_deltas(self,name,limit)

    def impacts(self,changed):
        changed=tuple(changed)
        out=super().impacts(changed)
        reported={(x['draft'],x['claim'],x['target']):x for x in out}
        for k in sorted(self.g.affected(keys=changed)):
            for name,loc in sorted(self.links.get(k,())):
                rec=self.drafts[name]
                for d in self.outstanding[name].get('drift',{}).get('queue',[]):
                    if d['src']!=loc:continue
                    item=reported.get((name,k,d['dst']))
                    if item is None:
                        item=dict(claim=k,draft=name,stamp=rec['stamp'],target=d['dst'],
                                  downstream=rec['bindings'].get(d['dst']),can_authorize=False)
                        out.append(item)
                    item.update(tier='review',disagreement=d['ticket'])
        return out
