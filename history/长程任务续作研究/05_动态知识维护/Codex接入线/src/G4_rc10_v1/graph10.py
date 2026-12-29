"""One G4 branch. Confirmed premises live in Guard10; inferred links can only
generate rechecks. A split read is never an authorization to write a claim.
"""
from copy import deepcopy
from collections import Counter,defaultdict
from base10 import *
from guard10 import Guard10
from lookup10 import Evidence10
from binding10 import CheckedRouter as Router, BoundSegments as Segments
from refill10 import replenish
from edges10 import bound_receipt
from clause10 import ClauseEvidenceIndex
from graph9 import _groups
from relation4 import units
from revision9 import intake,Delivery9,hydrate
import re

def split(body,epoch):
    """rc4 offsets, retain short statements too. Don't merge repeated phrases."""
    last=0;parts=[]
    for a,b,s in units(body):
        parts.append((str(epoch)+'@'+str(a),s,not parts or '\n' in body[last:a]))
        last=b
    return parts

def alignment(parts):
    h='';c=[];b=-1
    for i,(k,s,new) in enumerate(parts):
        head=bool(re.match(r'^\s*#{1,6}\s+',s))
        if i==0 or new or head or re.match(r'^\s*[-*+]\s+',s):b+=1
        if head:h=s
        c.append([k,s,b,h])
    return c

def inherited(old,new):
    # Rebind only unique, verbatim, same-heading pairs. A full intervening
    # text comparison preserves local antecedents and order. No fact promotion.
    if not old:return [],[]
    a,b=old['coords'],new['coords']
    def ids(w):return [(s,h) for k,s,g,h in w]
    aa,bb=ids(a),ids(b)
    ca,cb=Counter(aa),Counter(bb)
    pos={v:i for i,v in enumerate(bb) if cb[v]==1}
    loc={k:i for i,(k,*_) in enumerate(a)}
    retained=[];expired=[]
    for e in [e for e in old['edges'] if 'semantic' in e['reason']]+old.get('history',[]):
        x,y=loc[e['src']],loc[e['dst']]
        j,l=pos.get(aa[x]),pos.get(aa[y])
        if (j is None or l is None or ca[aa[x]]!=1 or ca[aa[y]]!=1 or y-x!=l-j
                or [(s,z-a[min(x,y)][2],h) for k,s,z,h in a[min(x,y):max(x,y)+1]]!=
                   [(s,z-b[min(j,l)][2],h) for k,s,z,h in b[min(j,l):max(j,l)+1]]):
            expired.append([e['src'],e['dst']]);continue
        retained.append(dict(src=b[j][0],dst=b[l][0],previous=[e['src'],e['dst']],
            old=old['stamp'],new=new['stamp'],tier='review',can_authorize=False))
    return retained,expired

class Network10:
    def __init__(self,g=None,d=None):
        self.g=g if g is not None else Guard10()
        require(isinstance(self.g,Guard10),'unprotected graph')
        self.d=d if d is not None else Delivery9()
        self.route=Router()
        self.reader=Evidence10(self.g,self.d)
        self.text=ClauseEvidenceIndex()
        self.drafts={}
        self.links=defaultdict(set)
        self.outstanding={}
        self.log=[]
        self.backlog={}
        self.closed={}
        self.realign=True

    def prepare(self,z,parts=1):
        require(self.g.epoch<z.epoch,'current or earlier task')
        p=self.route.plan(z,self.g)
        if not p['tasks']:return None
        s=Segments(z,self.g,p,parts)
        s.branch=self.g.net.trace;s.turn=len(s.branch);s.at=self.g.epoch
        s.identity=fp([s.views,s.rows,s.sources,s.stamp,s.plan])
        return s

    def tick(self,z):
        """No-change periods still have a deadline and may add origin aliases."""
        require(z.epoch>self.g.epoch and not self.route.plan(z,self.g)['tasks'],'not an empty delta')
        return self.g.advance(z.epoch,[z.db[i] for i in z.new],{},{})

    def check(self,s):
        require(s.branch is self.g.net.trace and s.at==self.g.epoch and s.turn==len(s.branch),'stale transaction')
        require(s.identity==fp([s.views,s.rows,s.sources,s.stamp,s.plan]),'material drift')
        require(s.plan==self.route.plan(s.z,self.g),'source drift')

    def review(self,s,pages,limit=4096):
        self.check(s)
        require(len(pages)==len(s.views),'partial proposal')
        batch=sum(pages,[])
        for r in batch:
            require(set(r)=={'key','scope','text','use','state','requires','evidence'},'unexpected field')
            require(all(isinstance(r[f],str) for f in ('key','scope','text','use','state')) and
                    isinstance(r['evidence'],list) and all(isinstance(x,str) for x in r['evidence']) and
                    r['state'] in ('valid','pending','revoked') and r['key'].strip() and
                    not r['key'].strip().startswith('use:'),'invalid proposal')
            _groups(r['requires'])
            require(all(x==x.strip() and x!=r['key'].strip() for g in r['requires'] for x in g),'bad parent')
        require(len({r['key'].strip() for r in batch})==len(batch),'duplicate proposed key')
        checklist=[replenish(s,j,c,limit,peers=sum(pages[:j],[])) for j,c in enumerate(pages,1)]
        held={k for c in checklist for k in c['pending']}
        blocked={k for c in checklist for k in c['invalid']}
        if any(c['over'] for c in checklist):blocked.update(held)
        changed=set()
        for r in batch:
            k=r['key'].strip()
            if k not in self.g.table:continue
            old=self.g.table[k]
            if k not in s.rows:blocked.add(k)
            if (any(r[f]!=old[f] for f in ('state','scope','text','use','evidence')) or
                 r['requires']!=self.g.rules[k]):changed.add(k)
        return dict(checks=checklist,held=sorted(held|blocked|changed),unseen_or_invalid=sorted(blocked),
                    substitutions=sorted(changed),tokens=sum(c['tokens'] for c in checklist),stamp=s.stamp,
                    ticket=fp([s.identity,pages,[x['receipt'] for x in checklist],sorted(changed),sorted(blocked)]))

    def apply(self,s,pages,*,reviewed=()):
        # A human/trusted external judgment is necessary for any protected
        # substitution. Never infer approval from the existence of a receipt.
        job=self.review(s,pages)
        raw={'changes':sum(pages,[])}
        if job['unseen_or_invalid']:
            return dict(applied=False,review=job)
        if job['held']:
            rows,rules,checks=hydrate(s.z,self.g,raw,s.sources)
            docs=[s.z.db[i] for i in s.z.new]
            args=(s.z.epoch,docs,rows,rules)
            req={k:self.g.request(*args,k) for k in job['held'] if k in rows and rows[k]['state']=='valid'}
            if not reviewed or set(req)!=set(job['held']):
                return dict(applied=False,review=job,requests=req)
            require({c['key'] for c in reviewed}==set(req) and all(c.get('batch')==job['ticket'] for c in reviewed),'stale batch')
            data=dict(change=self.g.reviewed_advance(*args,reviewed),checks=checks)
        else:
            require(not reviewed,'unrequested decisions')
            data=intake(s.z,self.g,raw,s.sources)
        return dict(applied=True,review=job,details=data,alerts=self.impacts(data['change']['changed']))

    def supplemental(self,s,pages,limit=4096):
        from rescue10 import gaps
        return gaps(self,s,pages,limit)

    def review_read(self,s,pages,limit=OPEN):
        from packet10 import review_packet
        return review_packet(self,s,pages,limit)

    def commit_pending(self,s,pages):
        """Explicitly isolate unconfirmed changes. Do not assert a retraction
        merely because a new statement requests one. Retain old proof in the
        transaction history and keep its previous contents beside the request.
        This is a graph operation, not a model submission or a grade.
        """
        job=self.review(s,pages)
        require(not job['unseen_or_invalid'],'unavailable evidence')
        raw={'changes':sum(pages,[])}
        rows,rules,checks=hydrate(s.z,self.g,raw,s.sources)
        held=set(job['held'])
        require(len(rows)==len(raw['changes']) and held<=rows.keys(),'incomplete rows')
        for key in held:
            proposal=deepcopy(rows[key])
            if key in self.g.table:
                # The challenged text, its original pins and old premises remain
                # recoverable. A proposal cannot overwrite them during quarantine.
                prior=self.g.net.fields['claim',key]['value']
                if self.g.table[key]['state']=='revoked':
                    raise ValueError('revocation remains locked')
                rows[key]=deepcopy(prior['row'])
                rules[key]=deepcopy(self.g.rules[key])
            rows[key].update(state='pending',use='',unresolved=dict(ticket=job['ticket'],
                proposal=proposal,groups=next(c['requires'] for c in raw['changes'] if c['key'].strip()==key)))
        action=self.g.advance(s.z.epoch,[s.z.db[i] for i in s.z.new],rows,rules)
        return dict(change=action,held=sorted(held),alerts=self.impacts(action['changed']),checks=checks)

    def observe_raw(self,name,at,body,*,epoch,semantic=None,extractor='none'):
        """Extract positional keys unless unambiguous local declarations exist."""
        parts=split(body,epoch)
        pattern=r'^\s*(?:[-*]\s*)?([a-zA-Z][a-zA-Z0-9_-]{0,30}|[\u3400-\u9fff]{2,8})[：:]'
        labels=[m[1] if (m:=re.match(pattern,s)) else None for k,s,n in parts]
        counts=Counter(labels)
        # A standalone heading ('execution decision: ...') is not a named premise.
        linked=any(label and counts[label]==1 and any(j!=i and label in t for j,(_,t,_) in enumerate(parts))
                   for i,label in enumerate(labels))
        named=[(label if linked and label and counts[label]==1 else k,s,n) for (k,s,n),label in zip(parts,labels)]
        auto={k:k for k,s,n in named if k in self.g.table and
              s.split('：',1)[-1].split(':',1)[-1].strip()==self.g.table[k]['text']}
        return self.observe(name,at,named,semantic,extractor,auto)

    def query(self,z,keys,purpose,limit=4096,scopes=None):
        return self.reader.query(z,keys,purpose,limit,scopes)

    def observe(self,name,at,parts,semantic=None,extractor='none',bindings=None):
        """Bindings are explicit locations in a prior result, never model grades."""
        prior=self.drafts.get(name);parts=list(parts);mapped=dict(bindings or {})
        require(not prior or at>=prior['at'],'backdated draft')
        require(at<=self.g.epoch and bool(at),'unobserved draft')
        require(all(v in self.g.table for v in mapped.values()) and set(mapped)<={x[0] for x in parts},'bad location')
        coords=alignment(parts)
        same=prior and prior['coords']==coords
        if same and not semantic and prior['receipt'] is not None:
            semantic=prior['receipt'];extractor=prior['extractor']
        moved=False
        if self.realign and prior and not same and semantic is None and prior['receipt'] is not None:
            a,b=prior['coords'],coords
            def offset_only(k):
                return re.fullmatch(r'[0-9]+@[0-9]+',k) is not None
            if (a and len(a)==len(b) and all(x[1:]==y[1:] and offset_only(x[0]) and
                    offset_only(y[0]) for x,y in zip(a,b)) and
                    len({(x[1],x[3]) for x in a})==len(a)):
                # Coordinates changed, but the entire statement sequence, breaks,
                # headings and roles are unchanged. Rebind proposals, not proof.
                keys={x[0]:y[0] for x,y in zip(a,b)}
                cached=prior['receipt']([tuple(x[:3]) for x in a])
                revised=[dict(e,src=keys[e['src']],dst=keys[e['dst']]) for e in cached]
                semantic=bound_receipt([tuple(y[:3]) for y in b],revised)
                extractor=prior['extractor']
                moved=True
        if semantic is not None:require(hasattr(semantic,'receipt'),'only bound extractions')
        obj=self.text.update(name,parts,semantic,extractor=extractor)
        obj['aligned']=moved
        mark=fp([obj['version'],at,mapped])
        active=dict(parts=deepcopy(parts),at=at,stamp=mark,version=obj['version'],coords=coords,edges=deepcopy(obj['edges']),
                    bindings=mapped,receipt=semantic,extractor=extractor)
        if prior and prior['stamp']==mark:
            return dict(**obj,stamp=mark,history=deepcopy(prior['history']),expired=deepcopy(prior['expired']))
        history,expired=inherited(prior,active) if prior and not same and not moved else ([],[])
        if history and semantic is not None:
            history=[]
        if same and not semantic:
            history=deepcopy(prior['history']);expired=deepcopy(prior['expired'])
            for h in history:h['new']=mark
        active.update(history=history,expired=expired)
        if prior:
            for loc,k in prior['bindings'].items():self.links[k].discard((name,loc))
        for loc,k in mapped.items():self.links[k].add((name,loc))
        self.drafts[name]=active
        self.log.append((name,mark,at))
        if expired and not same:
            for x,y in expired:
                old=prior['stamp']
                self.backlog[fp([name,old,mark,x,y])]=dict(name=name,src=x,dst=y,
                    old=old,new=mark,can_authorize=False,anchors=[r for r in prior['coords'] if r[0] in (x,y)])
        self.outstanding[name]=dict(expired=expired,old=prior['stamp'] if prior else None,
                                    new=mark,needs_new_review=semantic is None or moved)
        return dict(**obj,stamp=mark,history=deepcopy(history),expired=deepcopy(expired))

    def close_alert(self,key,stamp,reviewer,reason):
        record=self.backlog[key]
        require(self.drafts[record['name']]['stamp']==stamp and reviewer.strip() and reason.strip(),'bad close')
        self.closed[key]=dict(record=record,at=stamp,reviewer=reviewer,reason=reason)
        del self.backlog[key]

    def impacts(self,changed):
        """Only one unconfirmed step; do not cascade inferred links."""
        out=[]
        for k in sorted(self.g.affected(keys=changed)):
            for name,loc in sorted(self.links.get(k,())):
                rec=self.drafts[name]
                hits=self.text.review(name,[loc])
                unseen={e['dst'] for e in rec['edges'] if e['src']==loc}
                for e in hits+[p for p in rec['history'] if p['src']==loc and p['dst'] not in unseen]:
                    out.append(dict(claim=k,draft=name,stamp=rec['stamp'],target=e['dst'],
                            downstream=rec['bindings'].get(e['dst']),tier=e['tier'],can_authorize=False))
        return out

    def checkpoint(self):
        """Keep active frames and bound semantic proposals once. Rebuild transient
        indexes on restart. Exact original documents remain in the source archive."""
        import json
        serial={}
        for name,r in self.drafts.items():
            cb=r['receipt']
            serial[name]=dict(at=r['at'],parts=r['parts'],bindings=r['bindings'],stamp=r['stamp'],
                history=r['history'],expired=r['expired'],extractor=r['extractor'],
                semantic=None if cb is None else cb([tuple(x[:3]) for x in r['coords']]))
        state=dict(version='G4-rc10',graph=self.g.snapshot(),active=serial,
                   files=self.d.files,posts=dict(self.d.posts),log=self.log,outstanding=self.outstanding,
                   backlog=self.backlog,closed=self.closed)
        data=json.loads(fmt(state))
        return dict(data=data,sha=fp(data))

    @classmethod
    def restore(cls,checkpoint):
        body=deepcopy(checkpoint['data'])
        require(body['version']=='G4-rc10' and fp(body)==checkpoint['sha'],'checkpoint drift')
        n=cls(Guard10.restore(body['graph']))
        n.d.files=body['files']
        for k,v in body['posts'].items():n.d.posts[k]=[tuple(t) for t in v]
        for name,r in body['active'].items():
            cb=r['semantic']
            if cb is not None:
                cb=bound_receipt([tuple(x[:3]) for x in alignment(r['parts'])],cb)
            obj=n.observe(name,r['at'],r['parts'],cb,r['extractor'],r['bindings'])
            require(obj['stamp']==r['stamp'],'extraction changed')
            n.drafts[name].update(history=r['history'],expired=r['expired'])
        n.log=[tuple(x) for x in body['log']]
        n.outstanding=body['outstanding'];n.backlog=body['backlog'];n.closed=body['closed']
        return n
