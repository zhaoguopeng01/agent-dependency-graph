"""G5.5: single trusted trajectory, host-supplied policy, advisory evidence only.
The graph object is privileged. Only its purpose-filtered material is shareable.
"""
from pathlib import Path
import sys
import hashlib
import csv
import io
from copy import deepcopy

HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'G5_4_v1'
BASE_PIN='475bb398b61805044e2758b695c05f062375b12ccaa7e9434b8775ebb1d58547'
if hashlib.sha256((PREV/'g54.py').read_bytes()).hexdigest()!=BASE_PIN:
    raise ValueError('wrong parent')
sys.path.insert(0,str(PREV))
try:
    import g54
    if Path(g54.__file__).resolve()!=PREV/'g54.py':raise ValueError('wrong parent module')
    from g54 import G54,require,sha,limits,encode,digest
finally:
    sys.path.pop(0)
from semantic55 import Semantic55

VERSION='G5.5'

def key(x):
    return type(x) is str and len(x)>0 and x==x.strip() and all(ord(c)>=32 for c in x)

def require_path(p):
    require(key(p) and not any(x in ('','.','..') for x in p.split('/'))
            and '\\' not in p and ':' not in p,'invalid path')

def purposes(values):
    require(type(values) in (list,tuple) and all(key(v) for v in values)
            and len(set(values))==len(values),'invalid purpose list')
    return list(values)

def acl_update(old,patch):
    require(patch is None or type(patch) is dict,'access must be a mapping')
    acl=deepcopy(old)
    for path,allowed in (patch or {}).items():
        require_path(path)
        rights=purposes(allowed)
        require('*' not in rights or rights==['*'],'ambiguous access')
        acl[path]=rights
    return acl

def table_header(path,text):
    """The first physical line must be a complete, unique-key CSV schema."""
    if not path.casefold().endswith('.csv'):return None
    rows=csv.reader(io.StringIO(text,newline=''),strict=True)
    try:
        fields=next(rows)
        if (rows.line_num!=1 or len(fields)<2 or 'id' not in fields or
            len(fields)!=len(set(fields)) or not all(x.strip() for x in fields)):return None
        ids=set()
        for row in rows:
            if len(row)!=len(fields):return None
            key=row[fields.index('id')]
            if not key or key in ids:return None
            ids.add(key)
        return text.splitlines()[0].strip() if ids else None
    except (csv.Error,StopIteration):
        return None

def match(rule,purpose,stage):
    return (rule['purpose'] in ('*',purpose) and purpose not in rule['except_for']
            and rule['start']<=stage and (rule['end'] is None or stage<=rule['end']))

def normalize_rules(log,authority,stage,additions):
    require(type(additions) in (list,tuple),'rule list')
    indexed={r['id']:r for r in log}
    new=[]
    for item in additions:
        required={'id','issuer','action','purpose','effect','text'}
        require(type(item) is dict and required<=item.keys()<=required|{
            'start','end','except_for','supersedes'},'invalid rule metadata')
        require(all(key(item[k]) for k in required-{'text'}) and type(item['text']) is str and
                item['text'].strip() and item['effect'] in ('allow','deny','withdraw') and
                item['id'] not in indexed,'invalid rule')
        start=item.get('start',stage);end=item.get('end')
        require(type(start) is int and start>=stage and
                (end is None or type(end) is int and end>=start),'invalid effective period')
        exc=purposes(item.get('except_for',[]))
        require('*' not in exc,'invalid exceptions')
        target=item.get('supersedes')
        rank=authority.get(item['issuer'])
        enforceable=rank is not None
        if target is not None:
            require(key(target) and target in indexed,'unknown rule')
            prior=indexed[target]
            require(prior['action']==item['action'] and prior['purpose'] in ('*',item['purpose']),
                    'revision outside scope')
            # Naming a stronger directive does not confer its power.
            if prior['rank'] is not None and (rank is None or rank<prior['rank']):
                enforceable=False
        require(item['effect']!='withdraw' or target is not None,'withdraw must identify the directive')
        record=dict(item,rank=rank,stage=stage,start=start,end=end,except_for=exc,
                    supersedes=target,trusted=enforceable,text_sha=sha(item['text']))
        indexed[item['id']]=record
        new.append(record)
    return new

class G55(Semantic55,G54):
    def __init__(self,root,*,authorities=None):
        rights={'owner':100} if authorities is None else deepcopy(authorities)
        require(type(rights) is dict and all(key(k) and type(r) is int and r>=0 for k,r in rights.items()),
                'invalid trusted issuers')
        G54.__init__(self,root)
        self._state['v55']=dict(version=VERSION,authorities=rights,rules=[],acl={},supports=[],
                                ever_restricted=False)

    @property
    def _v(self):
        return self._state['v55']

    def publish(self,stage,files,task,*,access=None,rules=()):
        self._check(False)
        require(type(stage) is int and stage>self.stage and not self._active,'stage order')
        fresh=acl_update(self._v['acl'],access)
        additions=normalize_rules(self._v['rules'],self._v['authorities'],stage,rules)
        result=G54.publish(self,stage,files,task)
        self._v['acl']=fresh
        self._v['rules'].extend(additions)
        if any(v!=['*'] for v in fresh.values()):self._v['ever_restricted']=True
        self._release(stage)['access55']=deepcopy(fresh)
        if self._v['ever_restricted']:return {'stage':stage,'purpose_required':True}
        return result

    def end_stage(self,answer=''):
        parent=G54.end_stage(self,answer)
        return dict(version=VERSION,stage=parent['stage'],parent=parent,pin=digest(encode([VERSION,parent])))

    @classmethod
    def resume(cls,root,seal):
        require(type(seal) is dict and seal.get('version')==VERSION and type(seal.get('parent')) is dict and
                seal['parent'].get('stage')==seal.get('stage') and
                seal.get('pin')==digest(encode([VERSION,seal['parent']])),'invalid G5.5 seal')
        obj=super().resume(root,seal['parent'])
        try:
            require(obj._v['version']==VERSION and obj._release(obj.stage)['access55']==obj._v['acl'],
                    'stale access map')
            return obj
        except BaseException:
            obj.close()
            raise

    def _rules_for(self,purpose):
        applicable=[r for r in self._v['rules'] if match(r,purpose,self.stage)]
        suppressed=set()
        indexed={r['id']:r for r in self._v['rules']}
        # Replacement or named withdrawal retires *that lineage* in scope.
        # A replacement may temporarily lapse, but cannot resurrect a
        # grandparent while it still controls the requested purpose.
        for r in applicable:
            while r['trusted'] and r['supersedes'] and r['supersedes'] not in suppressed:
                prior=indexed[r['supersedes']]
                if purpose in prior['except_for']:break
                suppressed.add(prior['id'])
                r=prior
        return [dict(r,suppressed=r['id'] in suppressed) for r in applicable]

    def constraint(self,action,purpose):
        """A scoped reading of host directives, never a grant to execute."""
        self._check(False)
        require(key(action) and key(purpose),'invalid scope')
        records=[r for r in self._rules_for(purpose) if r['action']==action]
        active=[r for r in records if r['trusted'] and not r['suppressed'] and r['effect']!='withdraw']
        highest=max((r['rank'] for r in active),default=None)
        chosen=[r for r in active if r['rank']==highest]
        effects={r['effect'] for r in chosen}
        status='conflict' if len(effects)>1 else next(iter(effects),'unknown')
        _,hidden=self._visibility(purpose)
        visible=[r for r in chosen if not any(t.casefold() in encode(r).decode().casefold() for t in hidden)]
        return dict(status=status,action=action,purpose=purpose,stage=self.stage,
                    rules=deepcopy(visible),complete=len(visible)==len(chosen),can_authorize=False)

    def task(self,stage=None,*,purpose='*'):
        text=G54.task(self,stage)
        # G54.resume verifies the sealed task before installing its reader.
        if self._v['ever_restricted'] and hasattr(self,'_collector'):
            _,forbidden=self._visibility(purpose)
            if any(t.casefold() in text.casefold() for t in forbidden):return ''
        return text

    def _can(self,path,purpose,stage):
        # This release and the original release must both permit the view.
        for acl in (self._v['acl'],self._release(stage)['access55']):
            rights=acl.get(path,['*'])
            if '*' not in rights and purpose not in rights:return False
        return True

    def _source_text(self,path,n):
        if n==self.stage and self._active:
            return self._collector.docs.get(path,self._collector.work.get(path))
        release=self._release(n)
        pin=release['sources'].get(path) or release['work'].get(path)
        return self._body(pin) if pin else None

    def _new_use(self,use,text,*,current_support=False):
        require(type(use) is dict and {'purpose','first','last','origins'}<=use.keys()<={
            'purpose','first','last','origins','action'},'invalid declaration')
        purpose=use['purpose']
        require(key(purpose) and purpose!='*' and ('action' not in use or key(use['action'])) and
                type(use['origins']) is list,'invalid purpose')
        require(type(use['last']) is int,'explicit claim range required')
        phrase,_=limits(text,use['first'],use['last'])
        require(phrase.strip(),'empty claim')
        blocked,_=self._visibility(purpose)
        origins=[]
        for src in use['origins']:
            require(type(src) is dict and {'path','first','last'}<=src.keys()<={
                'path','first','last','stage'},'invalid origin fields')
            path=src['path'];n=src.get('stage',self.stage)
            require_path(path)
            require(type(n) is int and n<=self.stage and self._can(path,purpose,n),
                    'unknown or restricted origin')
            body=self._source_text(path,n)
            require(body is not None and (not current_support or n==self.stage) and
                    (n,path,sha(body)) not in blocked,'unknown, historical or restricted support')
            first,last=src['first'],src['last']
            require(type(last) is int,'explicit evidence range required')
            quote,_=limits(body,first,last)
            require(quote.strip(),'empty source')
            h=sha(body)
            read=any(a['path']==path and a['head']==h and a['stage']==n and
                     a['lo']<=first and a['hi']>=last and a['via']!='automatic'
                     for a in self._collector.readlog)
            origins.append(dict(path=path,stage=n,first=first,last=last,head=h,
                span=sha(quote),read=read,declared=not current_support,confirmed=False,
                historical=n!=self.stage))
        return dict(**{k:use[k] for k in ('purpose','action','first','last') if k in use},
                    stage=self.stage,claim_sha=sha(phrase),origins=origins,
                    kind='current-support' if current_support else 'author-declaration',
                    confirmed=False,can_authorize=False)

    def write(self,path,text,*,uses=None):
        self._check()
        require(type(text) is str and (uses is None or type(uses) is list),'invalid draft')
        claims=[self._new_use(u,text) for u in (uses or [])]
        require(all(path!=o['path'] or o['historical'] for u in claims for o in u['origins']),
                'draft may not substantiate itself')
        previous=self._state['entries'].get(path)
        if uses is None and previous and previous['head']==sha(text):
            claims=deepcopy(previous.get('uses',[]))
        response=G54.write(self,path,text)
        record=self._state['entries'][path]
        record['uses']=claims
        record['creation_id']=len(self._state['log'])-1
        return response

    def _write_isolated(self,path,text,uses,first_index):
        """The trusted author sees this window, not the host's other activity.
        Retain the complete observation ledger for other records at all times.
        """
        self._check()
        c=self._collector
        require(type(first_index) is int and 0<=first_index<=len(c.readlog)
                and type(uses) is list and type(text) is str,'invalid author window')
        observations=c.readlog
        window=observations[first_index:]
        seen={(x['path'],x['head']) for x in window if x['stage']==self.stage
              and x['via']!='automatic' and x['head']==x['span']}
        docs={p:t for p,t in self._files().items() if p!=path and (p,sha(t)) in seen}
        refs,errors=g54.references(text,docs,self.stage)
        # G54 writes a global offset and a local count. Move the prefix into
        # the global ledger temporarily, without changing any combined offset.
        ledger=self._state['reads']
        start=len(ledger)
        ledger.extend(observations[:first_index])
        c.readlog=window
        try:
            response=self.write(path,text,uses=uses)
            row=self._state['entries'][path]
            row['refs']=refs
            row['errors']=errors
            row['links']=[x for x in row['links'] if (x['path'],x['source_sha']) in seen
                          and not x.get('prior_only') and x.get('stage')==self.stage]
            return response
        finally:
            c.readlog=observations
            del ledger[start:]

    def add_support(self,path,use):
        """Post hoc support does not change the original declaration."""
        self._check()
        record=self._state['entries'][path]
        normalized=self._new_use(use,self._collector.work[path],current_support=True)
        require(normalized['origins'] and all(x['path']!=path for x in normalized['origins']),
                'actual distinct support required')
        support=dict(normalized,target=path,target_head=record['head'],creation_id=record['creation_id'])
        self._v['supports'].append(support)
        return deepcopy(support)

    def _support(self,row,as_of=None):
        out=[]
        n=self.stage if as_of is None else as_of
        for item in self._v['supports']:
            if item['creation_id']==row['creation_id'] and item['stage']<=n:
                current=(item['stage']==self.stage==n and
                         self._state['entries'][row['path']]['creation_id']==row['creation_id'] and
                         all(sha(self._files().get(x['path'],''))==x['head'] for x in item['origins']))
                out.append(dict(item,current=current))
        return deepcopy(out)

    def _notify(self,old,updated):
        if not updated:return
        start=len(self._state['events'])
        G54._notify(self,old,updated)
        # Declarations are advisory evidence. A named revision triggers a
        # question, even when the visible number has stayed the same.
        children={}
        for draft,row in self._state['entries'].items():
            for reference in row['links']+row['refs']:
                children.setdefault(reference['path'],set()).add(draft)
            for use in row.get('uses',[])+self._support(row):
                for origin in use['origins']:
                    p=origin['path']
                    children.setdefault(p,set()).add(draft)
                    if p not in updated:continue
                    prev=old[p];new=updated[p]
                    coord=None
                    if new is not None and origin['first']==origin['last'] and origin['head']==sha(prev):
                        coord=g54.impact.align(prev,new,origin['first']) or None
                    self._event(draft,p,use['kind'],sha(prev),sha(new) if new is not None else None,
                                original_pin=origin['head'],first=origin['first'],last=origin['last'],
                                new_line=coord,requires_context=coord is None,purpose=use['purpose'])
        visited={e['target'] for e in self._state['events'][start:]}
        queue=sorted(visited)
        while queue:
            changed=queue.pop()
            for name in sorted(children.get(changed,())):
                if name in visited:continue
                self._event(name,changed,'transitive-candidate',sha(self._collector.work[changed]),None)
                visited.add(name)
                queue.append(name)

    def inspect(self,path,*,stage=None,purpose='*'):
        self._check(False)
        n=self.stage if stage is None else stage
        require(self._can(path,purpose,n),'restricted draft')
        item=G54.inspect(self,path,stage=stage)
        restricted,_=self._visibility(purpose)
        require((n,path,item['head']) not in restricted,'restricted draft')
        item['support']=self._support(item,n)
        if purpose!='*':
            for group in ('uses','support'):
                item[group]=[u for u in item[group] if u['purpose']==purpose]
        return item

    def _pins(self,n):
        r=self._release(n)
        if self._active and n==self.stage:
            return {**r['sources'],**{p:sha(t) for p,t in self._collector.work.items()}}
        return {**r['sources'],**r['work']}

    def _visibility(self,purpose):
        """Current and originating ACLs, resolved per (release,path,version).
        Follow observed data flows and literal redisclosures conservatively.
        Unknown paraphrases still require a trusted host.
        """
        require(key(purpose),'invalid requested purpose')
        if not self._v['ever_restricted']:
            return set(),set()
        s=self._state
        versions={int(n):self._pins(int(n)) for n in s['releases']}
        all_pins={(n,p,h) for n,pins in versions.items() for p,h in pins.items()}
        all_pins.update((row['stage'],row['path'],row['head']) for row in s['log'])
        unavailable={p for p in self._v['acl'] if not self._can(p,purpose,self.stage)}
        blocked={(n,p,h) for n,p,h in all_pins if not self._can(p,purpose,n)}
        blocked.update((self.stage,p,None) for p in unavailable)
        if not blocked:return set(),set()
        # Compute once per view: never cache an allow decision across ACL updates.
        bodies={h:self._body(h) for _,_,h in all_pins}
        headers={(p,h):table_header(p,bodies[h]) for p,h in {(p,h) for _,p,h in all_pins}
                 if p.startswith('inputs/')}
        observations=s['reads']+self._collector.readlog
        consumers=[]
        for row in s['log']:
            n=row['stage'];p=row['path'];h=row['head']
            start=row['read_start']
            uses=row['uses']+self._support(row)
            cited=[x for u in uses for x in u['origins']]
            tracked=row['refs']+row['links']+observations[start:start+row['read_count']]+cited
            deps={(x['stage'],x['path'],x.get('head') or x.get('doc') or x['source_sha']) for x in tracked}
            consumers.append(((n,p,h),deps))
        # A calculation can change its actual inputs without writing new text.
        # Link each sealed edition to the receipts of that edition, not to
        # the latest receipt or to the observations preceding the first write.
        for n,pins in versions.items():
            receipts=s['receipts'] if self._active and n==self.stage else self._release(n)['receipts']
            for name,rec in receipts.items():
                deps={(rec['stage'],x['path'],x['version']) for x in rec['reads']}
                deps.update((rec['checked_stage'],x['path'],x['version']) for x in rec['validated'])
                consumers.append(((n,name,pins[name]),deps))
        while True:
            previous=len(blocked)
            forbidden=set(unavailable)
            forbidden.update(p[len('inputs/'):] for p in unavailable if p.startswith('inputs/'))
            # Protect prior hidden values, including explicit copies in task, policy
            # or working text. A newly visible *different* version may be shared.
            frozen={(p,h) for n,p,h in blocked if h}
            for p,h in frozen:
                # A new approved edition can share a heading with a protected
                # earlier edition. Only exact lines reissued in that source
                # qualify, never an earlier hidden body or unrelated alias.
                fresh=versions[self.stage].get(p)
                public=set()
                if (fresh and p in self._release(self.stage)['sources'] and
                    (self.stage,p,fresh) not in blocked and (p,fresh) not in frozen):
                    public={line.strip() for line in bodies[fresh].splitlines()}
                col=headers.get((p,h))
                shared=col and any(q!=p and headers.get((q,v))==col and
                     (self.stage,q,v) not in blocked and (q,v) not in frozen
                     for q,v in self._release(self.stage)['sources'].items())
                # Never exempt a matching data row. Only the first physical
                # line of an independently published, valid shared schema.
                forbidden.update(line.strip() for i,line in enumerate(bodies[h].splitlines())
                                 if line.strip() and line.strip() not in public and not (i==0 and shared))
            def marked(text):
                return any(t.casefold() in text.casefold() for t in forbidden)
            for pin,deps in consumers:
                n,p,h=pin
                if pin in blocked:continue
                if (deps & blocked or
                    (not deps and p not in self._release(n)['access55']) or marked(bodies[h])):
                    blocked.add(pin)
            for n,p,h in all_pins-blocked:
                if ((p,h) in frozen or marked(p) or marked(bodies[h])):
                    blocked.add((n,p,h))
            if len(blocked)==previous:
                return blocked,forbidden

    def visible_read(self,path,purpose,*,stage=None,lo=1,hi=None):
        self._check()
        n=self.stage if stage is None else stage
        restricted,_=self._visibility(purpose)
        require((not restricted or (n,path,self._pins(n).get(path)) not in restricted) and self._can(path,purpose,n),
                'restricted record')
        return G54.read(self,path,lo=lo,hi=hi,stage=stage)

    def read(self,path,*,stage=None,lo=1,hi=None,purpose='*'):
        return self.visible_read(path,purpose,stage=stage,lo=lo,hi=hi)

    def query(self,op,**kw):
        require(not self._v['ever_restricted'],'use purpose-scoped materials')
        return G54.query(self,op,**kw)

    def read_ref(self,ref,*,context=False):
        require(not self._v['ever_restricted'],'use purpose-scoped materials')
        return G54.read_ref(self,ref,context=context)

    def recheck(self,event,*,context=False):
        require(not self._v['ever_restricted'],'use purpose-scoped materials')
        return G54.recheck(self,event,context=context)

    def materials(self,purpose,*,since=0):
        """Current purpose view + all public source changes, including independent
        additions, removed paths and drafts with zero candidate edges.
        """
        self._check()
        require(key(purpose) and purpose!='*' and type(since) is int and 0<=since<=self.stage,
                'explicit purpose and release cursor required')
        blocked,forbidden=self._visibility(purpose)
        def denied(text):
            return any(t.casefold() in text.casefold() for t in forbidden)
        gaps=set()
        if blocked:gaps.add('incomplete-visibility')
        sources={p:t for p,t in self._collector.docs.items() if (self.stage,p,sha(t)) not in blocked}
        drafts={p:t for p,t in self._collector.work.items() if (self.stage,p,sha(t)) not in blocked}
        old={};prev=None;changes=[];work_changes=[]
        for n in sorted(map(int,self._state['releases'])):
            new=self._pins(n)
            if n>since:
                for p in sorted(set(old)|set(new)):
                    if old.get(p)==new.get(p):continue
                    if (prev,p,old.get(p)) in blocked or (n,p,new.get(p)) in blocked:continue
                    kind='added' if p not in old else 'removed' if p not in new else 'modified'
                    change=dict(stage=n,previous_stage=prev,path=p,kind=kind,
                         before=self._body(old[p]) if p in old else None,
                         after=self._body(new[p]) if p in new else None)
                    if p in self._release(n)['sources'] or prev and p in self._release(prev)['sources']:
                        changes.append(change)
                    elif kind!='added':
                        work_changes.append(change)
            old=new;prev=n
        uses={};support={}
        for name in drafts:
            row=self._state['entries'][name]
            def filtered(items):
                values=[]
                for item in items:
                    if item['purpose']!=purpose:continue
                    if any((o['stage'],o['path'],o['head']) in blocked for o in item['origins']) or denied(encode(item).decode()):
                        gaps.add('hidden-origin')
                        continue
                    values.append(deepcopy(item))
                return values
            uses[name]=filtered(row['uses'])
            support[name]=filtered(self._support(row))
        task=G54.task(self)
        if denied(task):task='';gaps.add('incomplete-task')
        policies=[]
        for rule in self._rules_for(purpose):
            if denied(encode(rule).decode()):gaps.add('incomplete-constraints')
            else:policies.append(deepcopy(rule))
        review=G54.review(self)
        candidates=sorted(set(review['union'])&drafts.keys())
        return dict(stage=self.stage,task=task,purpose=purpose,since=since,sources=sources,drafts=drafts,
                    changes=changes,work_changes=work_changes,uses=uses,support=support,candidates=candidates,
                    gaps=sorted(gaps),complete=not gaps,policies=policies)
