"""One graph. Only trusted callers can attest coverage or sign a review."""
from copy import copy,deepcopy
from local13 import require,fp,tokens,fmt
from network12 import Network12,Evidence12
from gate12 import UseGraph,assert_actor
from evidence12 import merge_lines
from demand13 import DemandGateMixin,Demand13Mixin

from bundle13 import Bundle13Mixin

class ScopeGraph(Bundle13Mixin,DemandGateMixin,UseGraph):
    def __init__(self):
        super().__init__()
        self.holds={}
    def unsettled(self):
        return deepcopy(self.holds)
    def request(self,epoch,docs,rows,rules,key):
        q=super().request(epoch,docs,rows,rules,key)
        return dict(q,ticket=fp([self._clock(),q['ticket']]))
    def clear_alert(self,k,ticket,lines,*,reviewer,reason):
        # A single circular may withdraw several different sources. Clearing
        # one target cannot clear a witness which has not been registered yet.
        pins=set(self.table[k]['pins'])|set(self.book['must'].get(k,{}))
        for by in self.book['supplements'].get(k,{}).values():pins.update(by)
        self._index_history()
        for (key,purpose),queue in self._hist_open.items():
            if key==k:
                for item in queue.values():
                    if set(item['notices'])&set(lines):pins.update(item['extra'])
        self._prior_conflict(k,pins)
        pins.update(a for a,s in self.bank.alias.items() if s in pins)
        checked=sorted([[s,i] for s in pins for i in lines if i in self._prior_notices.get(s,())])
        super().clear_alert(k,ticket,lines,reviewer=reviewer,reason=reason)
        self._event('notice targets checked',key=k,checked=checked)
    def _park(self,k,sid):
        self.holds.setdefault(k,{}).setdefault(sid,dict(version=self.bank.docs[sid]['version'],stage='unknown'))
    def _notices13(self):
        for k,ids in self.book['alerts'].items():
            for s in ids:
                self._park(k,s)
    def _late_facts(self,keys):
        for k in sorted(keys):
            sources=set(self.table[k]['pins'])|set(self.book['must'].get(k,{}))
            for by in self.book['supplements'].get(k,{}).values():sources.update(by)
            for sid in self._prior_conflict(k,sources):
                queue=self.book['alerts'].setdefault(k,[])
                if sid not in queue:
                    queue.append(sid);self._expire(k)
                self._park(k,sid)
    def _advance(self,epoch,docs,rows,rules,confirmed):
        docs=list(docs)
        fresh=[d['id'] for d in docs if d['id'] not in self.bank.docs and d['id'] not in self.bank.alias]
        unresolved={s for m in self.holds.values() for s in m}
        # A screened pending proposal is already part of the old table. Releasing
        # that exact proposal by signed review is not a new subject or a revision.
        released=set()
        for k in confirmed:
            parked=self.table.get(k,{}).get('unresolved') or {}
            if (k in rows and parked and self.table[k]['state']=='pending' and
                    fmt(parked.get('proposal'))==fmt(rows[k]) and
                    fmt(parked.get('groups'))==fmt(rules.get(k,[]))):
                released.add(k)
        edited=[k for k,r in rows.items() if k in self.table and not self._same_target(self.table[k],r)]
        ans=super()._advance(epoch,docs,rows,rules,confirmed)
        if edited:self._event('notice review reset',keys=sorted(edited))
        targets=set(rows)
        for i in fresh:
            if i in self.bank.alias:
                targets.update(k for kind,k in self.net.links.get(('source',self.bank.alias[i]),{}) if kind=='claim')
        self._late_facts(targets)
        for i in fresh:
            s=self.bank.alias.get(i,i)
            self.book['pending'][i]=[s,self.bank.docs[s]['version'],epoch]
        for k in set(rows)-released:
            if self.table[k]['state']=='revoked':continue
            # An old upper bound did not cover a newly added/rewritten subject.
            for s in unresolved:self._park(k,s)
        self._notices13()
        return ans
    def _uses_action(self,d,p):
        if super()._uses_action(d,p):return True
        # Reading a derived fact may itself rely on earlier *actions*. Do not
        # launder these via a text-only hop. Pure fact chains remain separate.
        # Mixed intermediates conservatively require their own use check.
        seen=set();todo=[p]
        while todo:
            a=todo.pop()
            if a in seen or a not in self.table:continue
            seen.add(a);row=self._info(a)
            for parent in row['expect']:
                if super()._uses_action(row,parent):return True
                todo.append(parent)
        return False
    def _eligible(self,k,p):
        if k in self.holds:return None
        return super()._eligible(k,p)
    def inspect_fact(self,key,purpose):
        result=super().inspect_fact(key,purpose)
        if self.book['pending'] and result['state']=='valid':
            return dict(result,state='pending',support=[],proof=[],hit=False)
        if any(x['key'] in self.holds for x in result['proof']):
            # Re-solve the cone with unavailable leaves masked. Do not poison
            # either the underlying fact state or its ordinary proof cache.
            view=copy(self)
            view.cache={};view._uses=copy(self._uses);view.stats=copy(self.stats)
            view.table=dict(self.table)
            for k in self.holds:view.table[k]=dict(self.table[k],state='pending')
            result=UseGraph.inspect_fact(view,key,purpose)
        for node in result['proof']:
            self._info(node['key'])
            view=self._excerpts(node['pins'])
            require({s:a[0] for s,a in view.items()}==node['versions'],'fact evidence drift')
        return result
    def _check_arrivals(self):
        for i,(s,v,t) in self.book['pending'].items():
            d=self.bank.docs[s]
            require(d['at']<=t<=self.epoch and self.bank.alias.get(i,i)==s and
                    fp([d['title'],d['body']])==v==d['version'],'arrival drift')
    def screen_changes(self,ticket,impact,*,reviewer,reason):
        # Legacy nonempty decisions have no fact/use distinction. Keep pending
        # until explicitly classified. Empty decisions require full examination.
        self._check_arrivals()
        found=super().screen_changes(ticket,impact,reviewer=reviewer,reason=reason)
        for i,keys in impact.items():
            for k in keys:self._park(k,self.bank.alias.get(i,i))
        self._notices13()
        return sorted(set(found)|self.affected(keys=self.holds))
    def bound_sources(self,ticket,upper,*,reviewer,reason):
        """A signed *complete* outer bound, never an automatic top-k."""
        assert_actor(reviewer,reason)
        self._check_arrivals()
        f=self.frontier()
        require(f['sources'] and f['ticket']==ticket and type(upper) is dict and
                upper.keys()==f['sources'].keys(),'unknown or stale scope')
        for i,keys in upper.items():
            require(type(keys) is list and all(type(k) is str and k in self.table for k in keys)
                    and len(keys)==len(set(keys)),'ambiguous scope')
        for i,keys in upper.items():
            for k in keys:self._park(k,f['sources'][i][0])
        self._notices13()
        self.book['pending'].clear()
        self._event('bounded scope',actor=reviewer,reason=reason,ticket=ticket,bounds=upper,
                    sources=f['sources'],holds=self.holds)
        return sorted(self.affected(keys=self.holds))
    def scope_read(self,k,sid,*,limit=16384):
        item=self.holds.get(k,{}).get(sid)
        require(item and not self.book['pending'] and type(limit)==int and limit>=0,'scope not ready')
        self._info(k)
        d=self.bank.docs[sid]
        require(d['at']<=self.epoch and item['version']==d['version']==fp([d['title'],d['body']]),'source drift')
        body=fmt([self.table[k],self.rules[k],sid,d['title'],list(enumerate(d['body'].splitlines(),1)),item])
        cost=tokens(body);ok=cost<=limit
        return dict(key=k,sid=sid,text=body if ok else '',needed=cost,over=not ok,can_authorize=False,
                    ticket=fp([self._clock(),body]) if ok else None)
    def settle_scope(self,q,*,verdict,lines,reviewer,reason):
        """fact = disputed until corrected or revoked. use = fact still holds."""
        assert_actor(reviewer,reason)
        k,s=q['key'],q['sid']
        require(not q['over'] and fmt(self.scope_read(k,s,limit=q['needed']))==fmt(q),'stale disposition')
        require(verdict in ('unchanged','use','fact','corrected'),'bad disposition')
        require(type(lines) is list and lines and all(type(x) is int for x in lines),'lines required')
        self._excerpts({s:lines})
        hold=self.holds[k][s];row=self.table[k]
        if hold['stage']=='fact':
            require(verdict=='corrected' and (row['state']=='revoked' or
                (row['state']=='valid' and row['text']!=hold['old'] and
                 set(hold['lines'])<=set(row['pins'].get(s,())))),'unrepaired fact')
        else:require(verdict!='corrected','no disputed fact')
        if verdict!='unchanged':
            self._expire(k)
            self.book['must'][k]=merge_lines(self.book['must'].get(k,{}),{s:lines})
        if verdict=='fact':
            hold.update(stage='fact',old=row['text'],lines=list(lines))
        else:
            del self.holds[k][s]
            if not self.holds[k]:del self.holds[k]
        self._event('scope decision',key=k,sid=s,ticket=q['ticket'],actor=reviewer,reason=reason,
                    decision=verdict,lines=lines)
        return sorted(self.affected(keys=[k]))
    def snapshot(self):
        data=super().snapshot()['data']
        data['scope13']=self.unsettled()
        data['review12']['requires_scope13']=fp(data['scope13'])
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,state):
        body=deepcopy(state['data'])
        require(fp(body)==state['sha'] and 'scope13' in body,'scope checkpoint required')
        require(body['review12'].pop('requires_scope13',None)==fp(body['scope13']),'scope journal drift')
        obj=super().restore(dict(data=body,sha=fp(body)))
        obj.holds=body['scope13']
        for k,items in obj.holds.items():
            require(k in obj.table and items and all(obj.bank.docs[s]['version']==h['version']
                    for s,h in items.items()),'dangling scope')
        return obj
    @classmethod
    def upgrade(cls,old):
        # No scope receipts for cold starts in rc12. Never assume coverage.
        require(type(old) is UseGraph,'rc12 upgrade only')
        state=old.snapshot()
        state['data']['scope13']={}
        state['data']['review12']['requires_scope13']=fp({})
        state['sha']=fp(state['data'])
        g=cls.restore(state)
        if g.bank.docs:
            g.book['pending']={i:[s,g.bank.docs[s]['version'],g.epoch] for i,s in
                {**{s:s for s in g.bank.docs},**g.bank.alias}.items()}
            g._late_facts(g.table)
            g._notices13()
            g._event('review legacy coverage',count=len(g.book['pending']))
        return g

class Network13(Demand13Mixin,Network12):
    def __init__(self,g=None,d=None):
        super().__init__(None if type(g) is ScopeGraph else g,d)
        self.g=g if type(g) is ScopeGraph else ScopeGraph.upgrade(self.g)
        self.reader=Evidence12(self.g,self.d)
    def checkpoint(self):
        data=dict(version='G4-rc13',base=super().checkpoint())
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,checkpoint):
        data=checkpoint['data']
        require(fp(data)==checkpoint['sha'] and data['version']=='G4-rc13','checkpoint drift')
        legacy=data['base']
        require(legacy['sha']==fp(legacy['data']) and legacy['data']['version']=='G4-rc12','parent drift')
        # Reuse the rc12 text restorer without exposing an unguarded UseGraph.
        n=super(Network12,cls).restore(legacy['data']['base'])
        n.g=ScopeGraph.restore(data['base']['data']['base']['data']['base']['base']['graph'])
        n.reader=Evidence12(n.g,n.d)
        return n
    def suggest_scope(self,top=5,limit=16384):
        from ranking13 import suggestions
        return suggestions(self.g,top,limit)
    def preview_scope(self,arrivals,*,top=5,limit=16384):
        """Pre-advance routing. Does not mutate the ledger or issue tickets."""
        from ranking13 import Index13
        require(type(top) is int and top>=0 and type(limit) is int and limit>=0,'bad preview')
        ix=Index13(self.g);seen=set();out=[]
        for d in arrivals:
            s=d['id']
            require(s not in seen and s not in self.g.bank.docs and s not in self.g.bank.alias,'duplicate id')
            seen.add(s);r=ix.sort(s,d)
            out.append(dict(id=s,original=s,title=d['title'],candidates=[
                [k,r['signals'][k]['subject'],r['signals'][k]['pins'],r['signals'][k]['notice']] for k in r['hybrid'][:top]]))
        body=fmt(out) if out else '';n=tokens(body)
        return dict(needed=n,text=body if n<=limit else '',over=n>limit,candidates=out if n<=limit else [],
                    can_authorize=False,ticket=None,coverage=False)
    def preview_groups(self,arrivals,*,limit=4096):
        from expand13 import packet
        return packet(self.g,arrivals,limit=limit)
