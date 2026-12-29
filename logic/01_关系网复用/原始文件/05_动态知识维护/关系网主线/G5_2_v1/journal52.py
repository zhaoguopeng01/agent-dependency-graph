"""Action-scoped projection over one G5.2 store. Only opaque typed pointers leave
the privileged channel. Historical dialogue, drafts and search hits are data.
"""
from copy import deepcopy
from collections import Counter
import unicodedata,secrets
from g51 import fmt,fp,require,valid
from reach52 import features,risk,titles
from workflow52 import landmarks

def overlap(q,row):
    a=features(q);b=set(row)
    return sum((2 if any(c.isdigit() for c in k) else 1) for k in a&b)
class Journal52:
    def _head52(self,kind,k):
        return fp([self.scope,kind,k])[:24]
    def record_exchange(self,thread,turn,request,answer,*,share=False,receipts=()):
        """Log completed, original text only. Never persist a prompt snapshot, secret,
        inference trace, or privileged instructions. Correlation is not approval."""
        require(all(valid(s) for s in [thread,turn,request]) and type(answer) is str,'dialogue')
        k='journal/'+self._head52('chat',[thread,turn])
        b=fmt(dict(request=request,answer=answer))
        if k in self._heads:
            previous=self.x['actions'][k]
            require(self._heads[k]['body']==fp(b) and previous['shared']==bool(share) and
                    previous['receipts']==list(receipts),'immutable exchange')
            return k
        head=self.file(k,b)
        self.x['actions'][k]=dict(type='exchange',node=k,head=head,thread=thread,turn=turn,
           terms=sorted(features(request+' '+answer)),roles=landmarks(answer),scope=self.scope,shared=bool(share),
           receipts=list(receipts),seq=self._heads[k]['seq'])
        return k

    def record_draft(self,name,text,*,who,purpose,question,mode='set',before=None,uses=(),limit=4096,share=False):
        z=self.write_artifact(name,text,who=who,purpose=purpose,question=question,mode=mode,
                              before=before,uses=uses,limit=limit)
        a=z['receipt'];b=z['check'];items=b['evidence']
        links={item['path']:item['head'] for item in items}
        # A source explicitly cited, actually retrieved or missing can cause a recheck.
        # Reading without a stated or inferred dependence never supports a claim.
        for anchor in a['anchors']:
            if anchor['kind']=='source' and anchor['path'] is not None:links[anchor['path']]=anchor['source']
        old=self.x['actions'].get(a['node'])
        self.x['actions'][a['node']]=dict(type='draft',node=a['node'],head=a['version'],
              scope=self.scope,thread=who,shared=bool(share),terms=sorted(features(question+' '+self._body14(a['node']))),
              roles=landmarks(self._body14(a['node'])),purpose=purpose,question=question,uses=list(uses),anchors=deepcopy(a['anchors']),links=links,name=name,seq=self._heads[a['node']]['seq'],
              issues=b['issues'],check=b['key'],review=None,dirty=[],
              broken_ref=any(type(w) is str for w in a['unresolved']) or 'unresolved-citation' in b['issues'],
              upstream=list(old.get('upstream',())) if old and old['head']==a['version'] else [],
              prior_checks=(old.get('prior_checks',[])+[old['check']] if old else []))
        return z
    def _impact52(self,path,old,new):
        for k,row in self.x['actions'].items():
            if row['type']!='draft' or row.get('retired'):continue
            direct=path in row['links'] or path in row['uses']
            terms=set().union(*(r['terms'] for r in new['lines']))
            named=bool(set(new.get('mentions',[])) & {unicodedata.normalize('NFKC',p).casefold() for p in row['links']})
            signal=any(r['flags'] for r in new['lines'])
            indirect=named or (bool(terms & set(row['terms'])) and signal)
            if direct or indirect or row['node'] not in self._current14:
                dirty=set(row['dirty']);dirty.add(path)
                row['dirty']=sorted(dirty)
    def inspect_draft(self,name,*,limit=4096,question=None,purpose=None):
        self.available52()
        key='out/'+fp(name);row=self.x['actions'][key]
        require(row['type']=='draft' and not row.get('retired') and
                row['head']==self._heads[key]['version'],'withdrawn draft')
        question=question or row['question'];purpose=purpose or row['purpose']
        review=self.x['reviews'].get(row.get('review'))
        if review and self.draft_state(row,question=question,purpose=purpose)=='verified':
            branches=[part for part in review['groups'] if self._live_group(part)]
            if len(fmt(branches))+len(review['claim'])<=limit:
                return dict(scope=self.scope,key=row['review'],state='verified',basis=review['claim'],
                       sources=deepcopy(branches),ticket=None,evidence=[],issues=[],steps=['verified-reuse'],
                       meter=dict(reads=0,range_bytes=0,characters=0),can_authorize=False)
        return self._probe_artifact(key,purpose=purpose,question=question,limit=limit,required=row['uses'],refresh=True)
    def owner_check(self,name,*,revision,spans,actor,reason,claim,groups,limit=8192,depends=()):
        """Independent external review of a particular version, after an inconclusive
        retrieval. No online tool exposes this operation. Text, hashes, bounds and
        exact role are checked here. A signature is not inferred from a search hit.
        """
        self.available52()
        node='out/'+fp(name);row=self.x['actions'][node]
        require(revision==row['head']==self._heads[node]['version'] and not row.get('retired')
                and node in self._current14 and valid(actor) and valid(reason),'obsolete review target')
        require(type(spans) is list and spans and type(limit) is int and limit>0,'unbounded confirmation')
        pointers=[];reviewed=set()
        for span in spans:
            p=span['path'];d=self._visible(p)
            require(span['head']==d['head'],'changed review source')
            item=self.locate(p,lo=span['lo'],hi=span['hi'],version=d['version'],limit=limit)
            require(not item['over'] and valid(span['text']) and item['text']==span['text'],'unread or mismatched endorsement')
            limit-=item['needed']
            pointers.append(dict(path=p,lo=span['lo'],hi=span['hi'],version=d['version'],head=d['head'],hash=fp(item['text'])))
            reviewed.add(p)
        require(set(row['uses'])<=reviewed,'unreviewed requirement')
        ticket=secrets.token_hex(32)
        self._ephemeral[ticket]=dict(binding=[node,revision],epoch=self.x['events'],purpose=row['purpose'],
             question=row['question'],draft=self._body14(node),key=fp(['manual',self.scope,node,revision,row['check']]),
             required=list(row['uses']),pointers=pointers,issues=['verify-conditions'])
        try:
            z=self.accept_draft(name,ticket,groups=groups,claim=claim,reviewer=actor,reason=reason,disposition=reason,depends=depends)
        finally:self._ephemeral.pop(ticket,None)
        self.x['trail'].append(dict(kind='owner-check',review=z['key'],source=pointers,draft=revision,
               prior_issues=list(row['issues']),actor=actor,reason=reason))
        return z
    def accept_draft(self,name,ticket,**kw):
        key='out/'+fp(name);row=self.x['actions'][key]
        require(self._ephemeral.get(ticket,{}).get('binding')==[key,row['head']],'wrong confirmation')
        q=deepcopy(self._ephemeral[ticket])
        require(q['purpose']==row['purpose'] and q['question']==row['question'],'wrong scope for this draft')
        require(not row.get('broken_ref'),'repair unresolved quotation before review')
        # An independent confirmation may reject the counterevidence and
        # reason about it separately. It may not silently omit the change.
        pending=set(row['dirty'])
        old=self.x['reviews'].get(row.get('review'))
        if old:pending.update(old['reopen'])
        by_path={}
        for ref in q['pointers']:by_path.setdefault(ref['path'],[]).append((ref['lo'],ref['hi']))
        for path in pending:
            if self.x['sources'].get(path,{}).get('active'):
                require(path in by_path,'outstanding unexamined amendment')
        # Includes a correction that was already present when the draft was
        # written. Do not silently authorize a partial reading of a correction.
        named={unicodedata.normalize('NFKC',p).casefold() for p in set(row['links'])|set(by_path)}
        changes=self._posting()[2]
        for path,numbers in changes.items():
            current=self.x['sources'][path]
            refers=not named.isdisjoint(current.get('mentions',()))
            for no in numbers:
                terms=current['lines'][no-1]['terms']
                relevant=refers or path in pending or path in by_path or (
                    path in row['links'] and bool(set(terms)&set(row['terms'])))
                if relevant:
                    require(any(a<=no<=b for a,b in by_path.get(path,[])),'unreviewed correction')
        used={i for branch in kw.get('groups',[]) for i in branch}
        inferred=set()
        for anchor in row.get('anchors',[]):
            if anchor.get('kind')=='draft':
                parent=self.x['actions'][anchor['node']]
                require(parent['head']==anchor['source'] and self.draft_state(parent,question=row['question'],
                        purpose=row['purpose'])=='verified','unconfirmed work-product reference')
                require(parent['thread']==row['thread'] or parent['shared'],'private upstream')
                inferred.add(parent['review'])
                continue
            doc=self._visible(anchor['path'])
            require(doc['head']==anchor['source'],'citation must be rebound')
            for lo,hi in anchor['spans']:
                require(any(i in used and ref['path']==anchor['path'] and ref['lo']<=lo and hi<=ref['hi']
                        for i,ref in enumerate(q['pointers'])),'unreviewed explicit citation')
        # Re-review of an unchanged draft cannot drop a previously asserted
        # prerequisite. A fresh sign-off on the same upstream product can replace
        # a stale sign-off on it. A different product requires a revised draft.
        # Infer a structural pointer, but never let a new parent approval
        # enter unnoticed. The reviewer must acknowledge the precise dependency.
        require(inferred<=set(kw.get('depends',())),'review cited upstream approvals')
        upstream=set()
        for parent in kw.get('depends',()):
            r=self.x['reviews'].get(parent)
            require(r and self._usable52(r) and r.get('task')==fp(row['question']),'obsolete or foreign premise')
            targets={name for name in r.get('prereq',{}) if name.startswith('out/')}
            require(key not in targets,'circular approval')
            upstream.update(targets or {r['node']})
        require(set(row.get('upstream',[]))<=upstream,'prior dependency omitted')
        review=self.confirm(ticket,**kw)
        row.update(review=review['key'],dirty=[],upstream=sorted(upstream),links={p['path']:p['head'] for p in q['pointers']})
        return review
    def draft_state(self,row,*,question=None,purpose=None):
        if row.get('retired') or self._heads[row['node']]['role']=='deleted':return None
        if row['node'] not in self._current14:return 'changed'
        rev=self.x['reviews'].get(row.get('review'))
        if rev and self._usable52(rev) and not (set(row['dirty'])-row['links'].keys()):
            if (question is not None and question!=row['question']) or (purpose is not None and purpose!=row['purpose']):return 'review'
            return 'verified'
        return 'changed' if row.get('review') or row.get('dirty') else 'review'
    def catalog52(self,question,thread,*,child=False,query=None):
        # The caller binds the mission. Search words only determine ordering.
        self.available52()
        rank_for=query if query is not None else question
        rows=[];words=features(rank_for)
        for p,d in self.x['sources'].items():
            if not d['active']:continue
            self._visible(p)
            lines=d['lines']
            w=[len(words & set(r['terms'])) for r in lines]
            loc=max(range(len(w)),key=lambda i:w[i])
            score=max(w)+overlap(rank_for,features(p))
            rows.append((score,dict(id=self._head52('source',p),rev=d['head'][:24],first=loc+1,
               last=loc+1,state='source',kind='source',path=p,lines=len(lines),version=d['version'])))
        for k,row in self.x['actions'].items():
            if row['scope']!=self.scope or not (row['shared'] or row['thread']==thread):continue
            if child and row['type']!='draft':continue
            score=overlap(rank_for,row['terms'])
            if row['type']=='draft':
                state=self.draft_state(row,question=question)
                if not state:continue
                if state=='changed':score+=4
                name=row['name']
            else:
                if not score:continue
                name='prior-session'
                state='review'
            rows.append((score,dict(id=self._head52(row['type'],k),rev=row['head'][:24],first=1,last=1,
                       state=state,kind=row['type'],path=name,node=k)))
        rows.sort(key=lambda x:(-x[0],x[1]['id']))
        require(len(rows)==len({item['id'] for _,item in rows}),'pointer collision')
        return [s for _,s in rows]
    def describe52(self,item):
        self.available52()
        if item['kind']=='source':
            require(self._visible(item['path'])['head'][:24]==item['rev'],'expired source')
            return dict(**{k:item[k] for k in ['kind','path','state','id','rev','version','lines']},
                        roles=deepcopy(self.x['sources'][item['path']].get('roles',{})))
        row=self.x['actions'][item['node']]
        require(row['head'][:24]==item['rev'] and self._heads[row['node']]['version']==row['head'],'expired item')
        o={k:item[k] for k in ['kind','path','state','id','rev']}
        o['roles']=deepcopy(row.get('roles',{}))
        if row['type']=='draft':
            observed=self.draft_state(row)
            if observed!='verified':o['state']=observed
            o.update(dirty=list(row['dirty']))
        return o
