"""Post-submission gate. Validators are supplied by the task owner, never the scorer.
Untrusted proposals remain in the audit trail. A rejected value is not a usable source.
"""
from copy import deepcopy
from g52 import fp,fmt,require,valid

class Admission:
    def __init__(self,n,slot,contract,jobs,terminal):
        require(valid(slot) and terminal in jobs,'unknown operation')
        self.g=n;self.slot=slot;self.jobs=jobs;self.target=terminal;self.contract=contract
        self.active=False
        self.versions={}
    def maintain(self,values,locations,*,proposal=None):
        g=self.g
        state=g.x['decisions'].setdefault(self.slot,dict(stamp=None,active=None,paused=False))
        self.active=False
        state['paused']=True
        g.available52()
        offers={} if proposal is None else {self.target:proposal['content']}
        update=g.compute_batch(values,self.jobs,self.contract,pure=tuple(self.jobs),offers=offers)
        self.versions=update['versions']
        g.checked_value(self.target,self.versions)
        visited=set();roots=set()
        def trace(node):
            if node in visited:return
            visited.add(node)
            if node in self.jobs:
                for p in g.proofs[node]['sources']:trace(p)
            else:roots.add(node)
        trace(self.target)
        require(roots,'no grounded input')
        # Bind concrete visible sources in addition to normalized typed values.
        src={}
        for p in sorted(roots):
            require(isinstance(locations.get(p),(tuple,list)) and locations[p] and all(valid(k) for k in locations[p]),'missing source location')
            for name in locations[p]:
                if name.startswith('@absence/'):
                    key=name.split('/',1)[1];manifest=g.x['heads']['observer']
                    require(key not in manifest['files'] and
                        g._body14('manifest/'+key)==fmt(dict(inventory=fp(manifest['files']),present=False)),'incomplete manifest')
                    src[name]=g._heads['manifest/'+key]['version'];continue
                source=g._visible(name)
                if hasattr(g._bytes14,'verify_load'):g._bytes14.verify_load(source['hash'])
                src[name]=source['head']
        parents=g.proofs[self.target]['digest']
        stamp=fp([g.scope,self.slot,self.contract,parents,src])
        prev=state['active']
        if state['stamp']!=stamp:
            state['active']=None
            if prev:g.x['trail'].append(dict(kind='expired',slot=self.slot,receipt=prev,why='premises'))
        state.update(stamp=stamp,inputs=src,parents=parents)
        result=dict(stamp=stamp,inputs=src,steps={k:v['mode'] for k,v in update['steps'].items()},
                    invalidated=bool(prev and not state['active']),can_authorize=False)
        if proposal is not None:
            original=deepcopy(proposal['raw']);payload=deepcopy(proposal['content'])
            valid_value=update['steps'][self.target]['accepted'] is True
            ok=valid_value and proposal.get('admissible') is True
            rid=fp([self.slot,stamp,original,payload,ok,len(g.x['trail'])])
            # Even a failed attempt supersedes the last successful slot. Only a
            # later verified candidate can restore an explicitly changed outcome.
            state.update(active=rid if ok else None,last=rid,
                         published=g.x['heads'].get('observer',{}).get('release'))
            g.x['receipts'][rid]=dict(slot=self.slot,stamp=stamp,inputs=deepcopy(src),
                     raw=original,content=payload,accepted=ok,parents=parents,reason=proposal.get('reason',''))
            g.x['trail'].append(dict(kind='candidate',slot=self.slot,receipt=rid,previous=prev,
                                     stamp=stamp,accepted=ok))
            result.update(accepted=ok,content_ok=valid_value,receipt=rid)
        self.stamp=stamp
        state['paused']=False;self.active=True
        return deepcopy(result)
    def read(self):
        g=self.g;g.available52();st=g.x['decisions'][self.slot]
        require(self.active and not st['paused'] and st['active'] and self.stamp==st['stamp'],'candidate unavailable')
        row=g.x['receipts'][st['active']]
        require(st.get('last')==st['active'] and row['slot']==self.slot and row['inputs']==st['inputs'] and row['accepted'] and row['stamp']==self.stamp and row['parents']==g.proofs[self.target]['digest'],'candidate changed')
        for k,v in row['inputs'].items():
            if k.startswith('@absence/'):
                name=k.split('/',1)[1];manifest=g.x['heads']['observer']
                require(name not in manifest['files'] and g._heads['manifest/'+name]['version']==v and
                        g._body14('manifest/'+name)==fmt(dict(inventory=fp(manifest['files']),present=False)),'absence expired')
                continue
            src=g._visible(k);require(src['head']==v,'obsolete input')
            if hasattr(g._bytes14,'verify_load'):g._bytes14.verify_load(src['hash'])
            else:require(fp(g._bytes14[src['hash']])==src['hash'],'input drift')
        value=g.checked_value(self.target,self.versions)
        require(fmt(row['content'])==fmt(value),'candidate drift')
        return deepcopy(row['content'])

    def carry(self,release,*,include=False):
        """Project only earlier, actually submitted data into the next mission.
        This cannot issue a grade, present the computed target, select a different
        task, or create a candidate from a cached result. The caller authorizes
        access to this slot independently of model-supplied search terms.
        """
        g=self.g;g.available52()
        st=g.x['decisions'][self.slot]
        require(self.active and not st['paused'] and self.stamp==st['stamp'],'wrong decision epoch')
        require(type(release) is int and release==g.x['heads']['observer'].get('release'),'wrong handoff epoch')
        at=st.get('published')
        if at is None or at>=release:return None
        # Hold and supersession have identical external representations. A
        # consumer is told to recheck, not whether a previous action was correct.
        value=None
        if st['active']:
            value=self.read()
        status='review' if value is None else 'verified'
        desc=dict(id=g._head52('handoff',self.slot),rev=fp([st['last'],self.stamp,release,status])[:24],
                  first=1,last=1,state=status,kind='handoff',path='prior-submission',
                  origin=at,at=release)
        if include:
            desc.update(reusable=value is not None,historical=True,can_authorize=False)
            if value is not None:
                desc.update(record=value,inputs=deepcopy(st['inputs']))
        return desc
