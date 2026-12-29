"""Offline read plans over the rc10 transaction. No approvals or graph writes.
The only accepted verdict route stays in the protected graph. A retained read
context is not evidence of agreement. Unknown or changed readers start cold.
"""
from pathlib import Path
import sys
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import json
from itertools import chain

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'G4_rc10_v1'))
from base10 import fmt,fp,require,OPEN,tokens
from state_s import anchors
from guard10 import explicit_notices

def _deps(groups):
    return set(chain.from_iterable(groups))

def _components(specs):
    """Partition whole questions by shared inputs. Sharing saves material, not votes."""
    index,parents={},{}
    def root(k):
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    for k in sorted(specs):
        parents[k]=k
        for addr in specs[k]:
            other=index.setdefault(addr,k)
            a,b=root(k),root(other)
            if a!=b:parents[max(a,b)]=min(a,b)
    result=defaultdict(list)
    for k in sorted(specs):result[root(k)].append(k)
    return [v for _,v in sorted(result.items())]

class Review:
    def __init__(self,network,s,pages):
        job=network.review(s,pages)
        self.job=job;self.s=s;self.g=g=network.g;z=s.z
        self.held=set(job['held'])
        self.bad=set(job['unseen_or_invalid'])
        self.mapping={r['key'].strip():r for rs in pages for r in rs}
        self.direct={};self.entries={};self.dependencies={};self.notices={};self.marks={}
        self.back=defaultdict(set)
        refs=defaultdict(set)
        for i in z.new:
            for key in explicit_notices(z.db[i]):
                refs[g.bank.alias.get(key,key)].add(i)
        self.page={r['key'].strip():j for j,rs in enumerate(pages,1) for r in rs}
        checked={}
        for k in sorted(self.mapping):
            for p in _deps(self.mapping[k]['requires']):self.back[p].add(k)
        missing=set()
        def expand(k):
            if k in self.entries:return
            pins=set();deps=set();notices=set()
            if k in g.table:
                r=g.table[k]
                saved=g.net.fields['claim',k]
                require(r==dict(saved['value']['row'],state=saved['status']) and
                        g.rules.get(k,[])==saved['value']['groups'],'prior record drift')
                if k in s.rows:
                    require(s.rows[k]==[k,r['state'],r['scope'],r['text'],r['use'],r['evidence'],
                                        g.rules.get(k,[])],'unbound prior record')
                pins.update((i,no) for i,ns in r['pins'].items() for no in ns)
                deps|=_deps(g.rules.get(k,[]))
                notices.update(g._actions.get(k,()))
            if k in self.mapping:
                r=self.mapping[k]
                lines,errors=anchors(r['evidence'],z)
                if errors or not lines:missing.add(k)
                pins.update((i,no) for i,ns in lines.items() for no in ns)
                deps|=_deps(r['requires'])
            if k not in self.mapping and k not in g.table:missing.add(k)
            for i,no in pins:
                canonical=g.bank.alias.get(i,i)
                notices.update(g._notices.get(canonical,()))
                notices.update(refs.get(canonical,()))
            for i in {i for i,no in pins}|notices:
                if i in checked:continue
                require(i in z.db and z.db[i]['utc']<=z.epoch,'missing or future source')
                if i in s.sources:s.check(i)
                checked[i]=fp(z.db[i])
            self.direct[k]=pins
            self.dependencies[k]=deps
            self.notices[k]=notices
            self.entries[k]=fp([k,self.mapping.get(k),self.page.get(k),
                    g.net.fields.get(('claim',k)),g.rules.get(k),sorted(pins),sorted(notices),
                    [(i,checked[i]) for i in sorted({x for x,no in pins}|notices)]])
        self.specs={};self.reach={};self.obligations={};self.to_defer=set()
        self.base=fp(['rc11.read.v1',s.identity,s.at,s.turn,z.visible,z.epoch,z.words])
        for k in sorted(self.held):
            todo=[k];seen=set();points=set();alerts=set()
            while todo:
                p=todo.pop()
                if p in seen:continue
                expand(p)
                seen.add(p);todo.extend(self.dependencies[p]-seen)
                points.update(self.direct[p]);alerts.update(self.notices[p])
            self.specs[k]=({('key',p) for p in seen}|{('pin',i,no) for i,no in points}
                           |{('alert',i) for i in alerts})
            self.reach[k]=seen
            r=self.mapping[k]
            causes=[]
            if k in job['substitutions']:causes.append('substitution')
            if r['state']=='revoked':causes.append('withdrawal')
            if r['state']=='pending':causes.append('pending')
            if alerts:causes.append('adverse')
            if self.dependencies[k]:causes.append('premises')
            if seen&(missing|self.bad):causes.append('unresolved')
            if not causes:causes.append('not_visible')
            self.obligations[k]=dict(reasons=causes,premises=sorted(seen-{k}),adverse=sorted(alerts),
                 ticket=fp([self.base,causes,[self.entries[x] for x in sorted(seen)]]))
            # This new proposal is already explicitly undecided. Keep it
            # pending even if later read. Do not defer a source for any action.
            if (r['state']=='pending' and k not in g.table and not self.back[k] and not alerts
                and not (seen & (missing|self.bad)) and not g.affected(keys=[k])-{k}
                and not network.impacts([k])):
                self.to_defer.add(k)
        self.bad.update(missing)
        if self.bad:self.to_defer.clear()
        # Even absent an explicit dependency, avoid parking any active upstream.
        self.to_defer-=set().union(*(self.reach[k] for k in self.held-self.to_defer))

    def packet(self,active,limit=OPEN,*,retained=False):
        require(type(limit) is int and limit>=0,'review budget')
        active=set(active)
        require(active<=self.held,'unrecognized request')
        if self.bad:
            # A future or unavailable premise must not be promoted to evidence
            # merely because the full offline trace contains it.
            return dict(text='',needed=0,tokens=0,over=False,ticket=fp([self.base,self.job['ticket'],'invalid']),
                        view={},prior=[],current=[],adverse=[],groups=[],held=sorted(self.held),
                        obligations={k:dict(reasons=['unresolved']) for k in sorted(self.held)},requested=[],
                        deferred=[],retained=[],invalid=sorted(self.bad),unresolved=sorted(self.bad|self.held),
                        can_authorize=False)
        groups=_components({k:self.specs[k] for k in active})
        needed=set().union(*(self.reach[k] for k in active))
        g=self.g;z=self.s.z
        prior=sorted(needed&g.table.keys());current=sorted(needed&self.mapping.keys())
        lines=defaultdict(set);adverse=set()
        for k in needed:
            for i,no in self.direct[k]:lines[i].add(no)
            adverse.update(self.notices[k])
        view={i:sorted(ns) for i,ns in sorted(lines.items())}
        view.update(dict.fromkeys(sorted(adverse)))
        # Every logical field is retained verbatim including OR-of-AND groups.
        def row(k,old):
            r=g.table[k] if old else self.mapping[k]
            return [r['key'],r['state'],r['scope'],r['text'],r['use'],r['evidence'],
                    g.rules.get(k,[]) if old else r['requires']]
        records=[]
        for group in groups:
            records.append([row(k,False) for k in group])
        extras=[row(k,False) for k in current if k not in active]
        older=[row(k,True) for k in prior]
        if self.held-active and not retained:
            suffix='\n另存待核，不得授权 '+fmt(sorted(self.held-active))
        elif self.held-active:
            suffix='\n其余仍沿用同一阅读上下文，保留待核'
        else:suffix=''
        text=''
        if needed or (self.held and not retained):
            text='\n'.join(['复核 '+z.epoch+' '+self.job['ticket'][:16],z.words,
                '每项独判 [键,状态,范围,文本,用途,依据,前提组]',
                '分组待判 '+fmt(records),'同批前提 '+fmt(extras),'旧登记 '+fmt(older),
                '未充分读取 '+fmt(sorted(self.bad)),'不利更正 '+fmt(sorted(adverse))+suffix,
                z.render(view)])
        n=tokens(text);over=n>limit
        return dict(text=text if not over else '',needed=n,tokens=n if not over else 0,over=over,
                     ticket=fp([self.base,self.job['ticket'],text,sorted(active)]),view=view,
                     prior=prior,current=current,adverse=sorted(adverse),groups=groups,held=sorted(self.held),
                     obligations=deepcopy(self.obligations),requested=sorted(active),
                     deferred=[] if retained else sorted(self.held-active),
                     retained=sorted(self.held-active) if retained else [],
                     unresolved=sorted(self.bad| (active if over else set())),can_authorize=False)

def review_read(network,s,pages,limit=OPEN):
    r=Review(network,s,pages)
    return r.packet(r.held,limit)

def deferred_read(network,s,pages,limit=OPEN):
    r=Review(network,s,pages)
    return r.packet(r.held-r.to_defer,limit)

def deferred_followup(network,s,pages,limit=OPEN):
    r=Review(network,s,pages)
    # A second independent read always receives the full evidence for each
    # deferred question. Other active questions keep their original status.
    result=r.packet(r.to_defer,limit)
    if not r.to_defer:
        result.update(text='',tokens=0,needed=0,over=False)
    result.update(separate=sorted(r.held-r.to_defer),deferred=[])
    return result

@dataclass(frozen=True)
class _Retained:
    binding:str
    marks:tuple
    groups:tuple
    subjects:tuple
    anchor:str

def retain(network,s,pages,packet,*,reader):
    """Call only if the exact full packet actually remains in the same reader.
    This cache is in-process and cannot be submitted to the graph as a decision.
    """
    require(type(reader) is str and reader.strip(),'missing review context')
    r=Review(network,s,pages)
    require(not r.bad and r.held and packet==r.packet(r.held,packet['tokens']),'not a complete matching read')
    return _Retained(fp([r.base,reader]),tuple((k,v['ticket']) for k,v in r.obligations.items()),
                     tuple(tuple(g) for g in packet['groups']),tuple(sorted(r.mapping)),
                     fp([packet['ticket'],packet['text']]))

def incremental_read(network,s,pages,cache,*,reader,visible,limit=OPEN):
    """Only repeat evidence for changed groups if an earlier full read is still
    visible. Scope changes, new or removed proposals and bad data force full read."""
    r=Review(network,s,pages)
    if (not isinstance(cache,_Retained) or not isinstance(reader,str) or not reader.strip()
        or not isinstance(visible,dict)
        or cache.anchor!=fp([visible.get('ticket'),visible.get('text')])
        or cache.binding!=fp([r.base,reader]) or set(cache.subjects)!=r.mapping.keys() or r.bad):
        return r.packet(r.held,limit)
    old=dict(cache.marks)
    dirty={k for k,v in r.obligations.items() if old.get(k)!=v['ticket']}|(set(old)-r.held)
    # Expand over old AND new memberships, so moving a pin or changing a group
    # cannot sever a previous relationship and hide a required review.
    groups=[*cache.groups,*_components(r.specs)]
    while True:
        prior=len(dirty)
        for g in groups:
            if dirty.intersection(g):dirty.update(g)
        if len(dirty)==prior:break
    return r.packet(dirty&r.held,limit,retained=True)

def _records(text,z):
    lines=text.split('\n'+z.words+'\n',1)[1].split('\n',6)
    return tuple(json.loads(lines[i].split(' ',1)[1]) for i in (1,2,3))

def _rows(groups,extra):
    return {row[0]:row for row in [*chain.from_iterable(groups),*extra]}

def update_visible(network,s,pages,cache,*,reader,visible,limit=OPEN):
    """Optional lossless use-only update in an explicitly retained context.
    No change of claim, scope, proof, order, status or evidence is accepted
    through this narrower channel. Always compare the reconstructed packet."""
    require(type(limit) is int and limit>=0,'budget')
    r=Review(network,s,pages)
    full=r.packet(r.held,OPEN)
    def fallback():
        return dict(r.packet(r.held,limit),mode='full')
    if (not isinstance(cache,_Retained) or not isinstance(reader,str) or not reader.strip()
        or not isinstance(visible,dict) or full['over'] or not full['text'] or r.bad
        or cache.anchor!=fp([visible.get('ticket'),visible.get('text')])
        or cache.binding!=fp([r.base,reader]) or set(cache.subjects)!=r.mapping.keys()
        or set(dict(cache.marks))!=r.held):
        return fallback()
    old,extra,previous=_records(visible['text'],s.z)
    before=_rows(old,extra)
    after=_rows(*_records(full['text'],s.z)[:2])
    if before.keys()!=after.keys():return fallback()
    updates=[]
    for k,row in before.items():
        if row!=after[k]:
            row[4]=after[k][4]
            if row!=after[k]:return fallback()
            updates.append([k,row[4]])
    header=full['text'].split('\n',1)[0]
    rebound='\n'.join([header,s.z.words,'每项独判 [键,状态,范围,文本,用途,依据,前提组]',
                      '分组待判 '+fmt(old),'同批前提 '+fmt(extra),'旧登记 '+fmt(previous),
                      visible['text'].split('\n'+s.z.words+'\n',1)[1].split('\n',4)[4]])
    if rebound!=full['text']:return fallback()
    dirty=sorted(k for k,t in cache.marks if t!=r.obligations[k]['ticket'])
    # If the revision's provenance changed but the user's visible fields
    # did not (e.g. a different page), require the full reader to inspect it.
    if bool(updates)!=bool(dirty):return fallback()
    if not updates and full['ticket']!=visible['ticket']:return fallback()
    text='' if not updates else '\n'.join([header,'同一复核材料 '+visible['ticket'][:16]+
        '，仅替换同批用途 [键,新用途] '+fmt(updates),'重查 '+fmt(dirty)+'。原待判继续保留。'])
    size=tokens(text)
    if size>=full['tokens']:return fallback()
    return dict(full,mode='patch',text=text if size<=limit else '',tokens=size if size<=limit else 0,
                over=size>limit,needed=size,unresolved=dirty if size>limit else [],
                requested=dirty,retained=sorted(r.held-set(dirty)),patch_of=visible['ticket'],
                reconstructed=fp(rebound))
