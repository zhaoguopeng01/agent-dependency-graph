"""Use-specific review on the same graph as rc10. Only the trusted caller can
issue signed-off decisions. Hashes bind inputs, not identities or semantics.
An advisory link or a context receipt has no route to review_use().
"""
from copy import deepcopy
from collections import defaultdict
import re
from local12 import require,fmt,fp,tokens
from guard10 import Guard10, adverse, explicit_notices
from graph9 import _stamp, LazyNet
from evidence12 import augment,merge_lines
from library_s import _numbered

def text(s):
    return isinstance(s,str) and bool(s.strip())

def assert_actor(actor,why):
    require(text(actor) and text(why),'attributed assessment required')

def blank():
    return dict(policy='use.1',seq=0,chain='empty',pending={},generation={},cert={},events=[],must={},issues={},supplements={},alerts={},watch={})

class FactNet(LazyNet):
    def card(self,key,through=None):
        # A context-free projection has no purpose, so cannot expose an action.
        card=deepcopy(super().card(key,through))
        if card and key[0]=='claim':
            card[0]['row']['use']=''
            card[0]['row'].pop('unresolved',None)
            card[0].pop('past_use',None)
        return card

class UseGraph(Guard10):
    def __init__(self):
        super().__init__()
        self.net=FactNet('observation',self.bank,lambda k,r:('','pending'))
        self.book=blank()
        self.last_visits=()
    def _event(self,kind,**data):
        b=self.book
        b['seq']+=1
        event=dict(kind=kind,version=b['seq'],at=self.epoch,**deepcopy(data))
        b['chain']=fp([b['chain'],event])
        b['events'].append(event)
    def _advance(self,epoch,docs,rows,rules,confirmed):
        # An independent source frontier. Membership does not rely on term/edge extraction.
        docs=list(docs)
        arrived={d['id'] for d in docs if d['id'] not in self.bank.docs and d['id'] not in self.bank.alias}
        existing=bool(self.table)
        ans=super()._advance(epoch,docs,rows,rules,confirmed)
        # The legacy graph records a changed witness even when it switches
        # between two independently certified alternatives. Retain the certificate
        # iff only this witness (not the row/guard/conditions) changed.
        def content(record):
            return [record['status'],{a:b for a,b in record['value'].items() if a!='support'}]
        for patch in self.net.trace[-1]['patch']:
            if patch['key'][0]!='claim':continue
            if not patch['before'] or content(patch['before'])!=content(patch['after']):
                self._expire(patch['key'][1])
        if existing:
            for i in sorted(arrived):
                sid=self.bank.alias.get(i,i)
                self.book['pending'][i]=[sid,self.bank.docs[sid]['version'],epoch]
        # Independent title/body check for strongly addressed corrections.
        # Keep the underlying observation. A generic scope screen cannot clear
        # the alert; an explicit resolution with the opposing lines is needed.
        for i in sorted(arrived):
            sid=self.bank.alias.get(i,i)
            self._notice(sid)
        self._event('advance',changed=ans['changed'],arrived=sorted(arrived),delta=fp([self.net.trace[-1],docs]))
        return ans
    def _notice(self,sid):
        d=self.bank.docs[sid];title=d['title']
        targets=explicit_notices(dict(d,id=sid))
        if adverse(title) and adverse(d['body']):
            targets|=set(re.findall(r'(?<!\w)\d{5}(?!\w)',title))-{sid}
        for target in targets:
            src=self.bank.alias.get(target,target)
            direct={key for kind,key in self.net.links.get(('source',src),{})
                    if kind=='claim' and src in self.table[key]['pins']}
            for k in sorted(direct|set(self.book['watch'].get(src,()))):
                items=self.book['alerts'].setdefault(k,[])
                if sid not in items:
                    self._expire(k);items.append(sid)
    def clear_alert(self,k,ticket,lines,*,reviewer,reason):
        assert_actor(reviewer,reason)
        require(not self.book['pending'] and not self._actions.get(k),'finish source and factual review first')
        require(ticket==self.alert_ticket(k) and type(lines)==dict and set(lines)==set(self.book['alerts'][k]),
                'unexamined contrary sources')
        pins=merge_lines(lines)
        self._excerpts(pins)
        self.book['must'][k]=merge_lines(self.book['must'].get(k,{}),pins)
        self._expire(k)
        del self.book['alerts'][k]
        self._event('contrary reviewed',key=k,lines=pins,actor=reviewer,reason=reason)
    def alert_ticket(self,k):
        require(self.book['alerts'].get(k),'no notice')
        return fp([self._clock(),k,self.book['alerts'][k]])
    def source_index(self,limit=4096):
        # Independent coverage screen. Includes every unresolved document,
        # even when no identifier or reference was extracted. No negative inference.
        require(type(limit)==int and limit>=0,'bad budget')
        f=self.frontier()
        listing=[]
        for i,(s,v,epoch) in sorted(f['sources'].items()):
            d=self.bank.docs[s]
            require(d['version']==v==fp([d['title'],d['body']]),'stale source')
            listing.append([i,s,epoch,d['at'],d['title'],v[:16]])
        body=('新增或移入的原件须逐件判断影响范围。目录只能定位，不能代替原件。'+fmt(listing)) if listing else ''
        n=tokens(body)
        return dict(text=body if n<=limit else '',needed=n,over=n>limit,ticket=f['ticket'] if n<=limit else None,
                    count=len(listing),can_authorize=False)
    def _expire(self,k):
        b=self.book
        b['generation'][k]=b['generation'].get(k,0)+1
        b['cert'].pop(k,None)
        # A previously registered constraint survives an edit. Removing it
        # requires a fresh, explicit scope decision, never an implicit overwrite.
    def _clock(self):
        return [self.epoch,len(self.net.trace),self.book['chain'],self.book['seq'],self.book['policy']]
    def frontier(self):
        pending=self.book['pending']
        return dict(sources=deepcopy(pending),ticket=fp([self._clock(),pending]))
    def screen_changes(self,ticket,impact,*,reviewer,reason):
        """Every new ID must have an explicit disposition. Unknown => leave open.
        Empty per-source list means a trusted reviewer judged it unrelated.
        Nonempty entries give each affected target and lines requiring recheck."""
        assert_actor(reviewer,reason)
        current=self.frontier()
        require(current['sources'] and type(impact)==dict and impact.keys()==current['sources'].keys()
                and current['ticket']==ticket,'unexamined change or stale review')
        todo={}
        for i,targets in impact.items():
            require(type(targets)==dict,'coverage unknown')
            sid=current['sources'][i][0]
            for k,lines in targets.items():
                require(k in self.table,'invalid subject')
                pins=merge_lines({sid:lines})
                self._excerpts(pins)
                todo[k]=merge_lines(todo.get(k,{}),pins)
        for k,pins in todo.items():
            self._expire(k)
            self.book['must'][k]=merge_lines(self.book['must'].get(k,{}),pins)
        self.book['pending'].clear()
        self._event('coverage',actor=reviewer,reason=reason,impact=impact,ticket=ticket)
        return sorted(self.affected(keys=todo))
    def challenge(self,k,reason,*,reviewer):
        # A new policy, qualifying statement, or disputed interpretation can
        # arrive even if no document changed. Repetition cannot restore a permit.
        assert_actor(reviewer,reason)
        require(k in self.table,'unknown claim')
        self._expire(k)
        self.book['issues'].setdefault(k,[]).append([reviewer,reason])
        self._event('challenge',key=k,actor=reviewer,reason=reason)
        return sorted(self.affected(keys=[k]))
    def _excerpts(self,pins):
        shown={}
        for i,lines in pins.items():
            require(i in self.bank.docs,'missing original')
            d=self.bank.docs[i]; body=d['body'].splitlines()
            require(d['at']<=self.epoch and fp([d['title'],d['body']])==d['version'],'source drift')
            require(lines and all(type(n)==int and 1<=n<=len(body) for n in lines) and
                    any(body[n-1].strip() for n in lines),'invalid evidence lines')
            shown[i]=[d['version'],d['at'],_numbered(f"[{i}] {d['at']} {d['title']}",body,lines)]
        return shown
    def _row(self,k,raw):
        for f in ('key','text','scope','use'):
            require(type(raw.get(f))==str,'claim format')
        return super()._row(k,raw)
    def _info(self,k):
        v=self.net.fields['claim',k]
        require(self.table[k]==dict(v['value']['row'],state=v['status']) and self.rules[k]==v['value']['groups'],'uncommitted change')
        return v['value']
    def _base(self,k,purpose):
        return fp([self.book['policy'],self.book['generation'].get(k,0),k,purpose,
                   self.table[k],self.rules[k],self.book['must'].get(k,{})])
    def _choice(self,k,group):
        d=self._info(k)
        return fp([[p,self.book['generation'].get(p,0) if self._uses_action(d,p) else None,
            _stamp(self.table.get(p),d['row'].get('reads',{}).get(p,['text','use','purposes']))] for p in group])
    @staticmethod
    def _uses_action(d,p):
        return 'use' in d['row'].get('reads',{}).get(p,['text','use','purposes'])
    def inspect_fact(self,key,purpose):
        a=super().resolve(key,purpose)
        return dict(a,use='',can_authorize=False)
    def request_use(self,key,purpose,*,extra=None,limit=16384):
        require(key in self.table and text(purpose) and type(limit)==int and limit>=0,'invalid request')
        row=self.table[key];d=self._info(key)
        require(not self.book['pending'],'unscreened arrivals')
        require(not self.book['alerts'].get(key),'unresolved contrary report')
        require(row['state']=='valid' and text(row['use']) and not self._actions.get(key)
                and self.inspect_fact(key,purpose)['state']=='valid','fact unavailable')
        pins=merge_lines(augment(row['scope'],self.bank.docs,row['pins']),
                         self.book['must'].get(key,{}),self.book['supplements'].get(key,{}).get(purpose,{}),extra or {})
        view=self._excerpts(pins)
        # Old and new premises are not mixed. Review the current alternatives,
        # including their exact subject, value, use, applicability and state.
        parents={p:self.table.get(p) for p in sorted(d['expect'])}
        header=dict(key=key,at=self.epoch,purpose=purpose,scope=row['scope'],text=row['text'],
            use=row['use'],requires=self.rules[key],parents=parents,
            challenges=self.book['issues'].get(key,[]))
        body=fmt(header)+'\n'+'\n'.join(v[2] for v in view.values())
        n=tokens(body);ok=n<=limit
        sig=fp([self._clock(),self._base(key,purpose),header,view,pins])
        return dict(key=key,purpose=purpose,ticket=sig if ok else None,over=not ok,needed=n,tokens=n if ok else 0,
                    pins=pins if ok else {},text=body if ok else '',can_authorize=False)
    def review_use(self,request,*,actor,reason,decision,cited,groups=None,until=None):
        """Trusted adjudicator only. The submitter must NOT be wired to this API.
        Each accepted group is independently sufficient. [] denotes a grounded leaf.
        """
        assert_actor(actor,reason)
        require(decision in ('yes','no','unknown') and not request['over'],'invalid disposition')
        k=request['key'];p=request['purpose']
        expected=self.request_use(k,p,extra=request['pins'],limit=request['needed'])
        require(expected==request,'stale use assessment')
        require(until is None or (text(until) and until>self.epoch and len(until)==len(self.epoch)),'expired')
        seen=merge_lines(cited)
        require(all(set(lines)<=set(request['pins'].get(i,[])) for i,lines in seen.items()),'not shown')
        accepted={}
        if decision=='yes':
            require(all(set(n)<=set(seen.get(i,[])) for i,n in request['pins'].items()),'unresolved evidence')
            rules=self.rules[k] or [[]]
            if groups is None:
                require(len(rules)==1,'explicit alternatives required')
                groups=rules
            require(type(groups)==list and groups,'no proof')
            for group in groups:
                require(group in rules and fp(group) not in accepted and all(x in self.table for x in group),'bad branch')
                accepted[fp(group)]=self._choice(k,group)
        self._event('use',key=k,purpose=p,decision=decision,reviewer=actor,reason=reason,
            ticket=request['ticket'],lines=seen,branches=accepted,until=until)
        # Never forget a previously pointed-to exception on a retry or rejection.
        self.book['supplements'].setdefault(k,{})[p]=deepcopy(request['pins'])
        for sid in request['pins']:
            subscribers=self.book['watch'].setdefault(sid,[])
            if k not in subscribers:subscribers.append(k)
        if decision!='yes':
            self.book['issues'].setdefault(k,[]).append([actor,p,decision,reason])
        record=dict(base=self._base(k,p),pins=seen,branches=accepted,
            versions={i:self.bank.docs[i]['version'] for i in seen},
            seq=self.book['seq'],until=until,decision=decision)
        self.book['cert'].setdefault(k,{})[p]=record
        return self.resolve(k,p)
    def _eligible(self,k,p):
        row=self.table.get(k)
        if not row or row['state']!='valid' or not text(row['use']) or self._actions.get(k) or self.book['alerts'].get(k):return None
        if 'purposes' in row and p not in row['purposes']:return None
        self._info(k)
        cert=self.book['cert'].get(k,{}).get(p)
        if not cert or cert['decision']!='yes' or cert['base']!=self._base(k,p):return None
        if cert['until'] is not None and self.epoch>=cert['until']:return None
        if not cert['pins'] or any(self.bank.docs[i]['version']!=v for i,v in cert['versions'].items()):return None
        self._excerpts(cert['pins'])
        return cert
    def resolve(self,key,purpose):
        """Ask only for the live proof cone. Never use cached fact eligibility as use eligibility."""
        require(text(purpose),'purpose required')
        row=self.table[key]
        answer=dict(key=key,state='pending' if row['state']=='valid' else row['state'],
            fact_state=row['state'],use='',support=[],proof=[],hit=False,can_authorize=False,
            action_review=sorted(set(self._actions.get(key,()))|set(self.book['alerts'].get(key,()))),reason='unreviewed')
        self.last_visits=()
        if self.book['pending']:return dict(answer,reason='unscreened arrivals')
        todo=[key]; visited=set(); proposals={}; certs={}; facts={}
        while todo:
            k=todo.pop()
            if k in visited:continue
            visited.add(k)
            cert=self._eligible(k,purpose)
            if not cert:continue
            certs[k]=cert;d=self._info(k);choices=[]
            for group in self.rules[k] or [[]]:
                if fp(group) not in cert['branches'] or cert['branches'][fp(group)]!=self._choice(k,group):continue
                actions=[]; direct=[]
                for p in group:
                    mask=d['row'].get('reads',{}).get(p,['text','use','purposes'])
                    if d['expect'][p]!=_stamp(self.table.get(p),mask):break
                    if self._uses_action(d,p):
                        actions.append(p)
                    else:
                        if p not in facts:facts[p]=self.inspect_fact(p,purpose)
                        if facts[p]['state']!='valid':break
                        direct.append(p)
                else:
                    choices.append((group,actions,direct));todo.extend(actions)
            proposals[k]=choices
        self.last_visits=tuple(sorted(visited))
        # Least solution. Never seed a cycle from the previous epoch.
        ready={}
        waiting=defaultdict(list);left={};levels=[]
        for k,choices in proposals.items():
            for j,(_,parents,_) in enumerate(choices):
                branch=(k,j);left[branch]=len(parents)
                for p in parents:waiting[p].append(branch)
                if not parents:levels.append(branch)
        while levels:
            new=[]
            for k,j in sorted(levels):
                if k in ready:continue
                ready[k]=proposals[k][j]
                for branch in waiting[k]:
                    left[branch]-=1
                    if left[branch]==0:new.append(branch)
            levels=new
        if key not in ready:return answer
        proof={};agenda=[key];actions=set();extra={}; receipts={}
        while agenda:
            k=agenda.pop()
            if k in actions:continue
            actions.add(k)
            branch,parents,direct=ready[k];agenda.extend(parents)
            r=self.table[k];cert=certs[k]
            proof[k]=dict(key=k,pins=deepcopy(r['pins']),versions={i:self.bank.docs[i]['version'] for i in r['pins']})
            extra[k]=deepcopy(cert['pins']);receipts[k]=cert['seq']
            for p in direct:
                for node in facts[p]['proof']:proof.setdefault(node['key'],node)
        return dict(answer,state='valid',use=row['use'],support=list(ready[key][0]),proof=list(proof.values()),
                    can_authorize=True,reason='reviewed',use_lines=extra,receipts=receipts,hit=True)

    def plan_checks(self,purpose,changed,*,requested=()):
        """After a change, schedule the next independently decidable uses.
        This only emits work. Run again after each wave of signed decisions.
        No attempt to turn a conflict into acceptance on the next pass.
        """
        require(text(purpose),'purpose')
        due={k for k,by in self.book['cert'].items()
                if by.get(purpose,{}).get('until') and by[purpose]['until']<=self.epoch}
        scope=self.affected(keys=set(changed)|due)|set(requested)
        require(scope<=self.table.keys(),'unknown subject')
        if self.book['pending']:
            return dict(frontier=self.frontier(),check=[],waiting=sorted(scope),reused=[],declined=[])
        # Traverse only ancestors of the requested and impacted work.
        todo=list(scope)
        while todo:
            k=todo.pop()
            for p in self._info(k)['expect']:
                if p in self.table and p not in scope:
                    todo.append(p);scope.add(p)
        work=[];held=[];reuse=[];negative=[]
        ready={k for k in scope if self.resolve(k,purpose)['can_authorize']}
        for k in sorted(scope):
            if k in ready:reuse.append(k);continue
            row=self.table[k]; d=self._info(k)
            if (row['state']!='valid' or not text(row['use']) or self._actions.get(k) or self.book['alerts'].get(k)
                or self.inspect_fact(k,purpose)['state']!='valid'):
                held.append(k);continue
            cert=self.book['cert'].get(k,{}).get(purpose)
            if cert and cert['decision']!='yes' and k not in due:
                negative.append(k);continue
            # A previously approved downstream statement needs a new review
            # only if some complete premise group can now be used.
            if not self.rules[k] or any(all(
                    (p in ready if self._uses_action(d,p) else p in self.table and
                      self.inspect_fact(p,purpose)['state']=='valid') and
                    d['expect'][p]==_stamp(self.table[p],row.get('reads',{}).get(p,['text','use','purposes']))
                    for p in group) for group in self.rules[k]):
                work.append(k)
            else:held.append(k)
        return dict(frontier=None,check=work,waiting=held,reused=reuse,declined=negative)
    def status(self,purpose):
        return {k:self.resolve(k,purpose)['state'] for k in sorted(self.table)}
    def snapshot(self):
        # Preserve the journal even through the public single-graph entry point.
        base=super().snapshot()['data']
        base['review12']=deepcopy(self.book)
        return dict(data=base,sha=fp(base))
    @classmethod
    def restore(cls,state):
        body=state['data']
        require(fp(body)==state['sha'] and 'review12' in body,'full review snapshot required')
        b=body['review12']
        require(b.keys()==blank().keys() and b['policy']==blank()['policy'] and b['seq']==len(b['events']),'bad use journal')
        obj=super().restore(state)
        obj.book=deepcopy(b)
        return obj
    @classmethod
    def migrate(cls,g):
        require(type(g) is Guard10,'rc10 migration only')
        obj=super().restore(g.snapshot())
        # The fact-only snapshot has no prior accepted uses or coverage.
        # Make any such attempt to resume require a full source screen.
        obj.book['chain']=g.snapshot()['sha']
        for sid in sorted(obj.bank.docs):obj._notice(sid)
        obj.book['pending']={i:[sid,obj.bank.docs[sid]['version'],obj.epoch]
            for i,sid in {**{s:s for s in obj.bank.docs},**obj.bank.alias}.items()}
        return obj
