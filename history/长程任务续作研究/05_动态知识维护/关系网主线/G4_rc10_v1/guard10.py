"""G4-rc10 incremental validity guard. No model, task or scoring imports here.
The caller of reviewed_advance is the trusted adjudication boundary. Digests
detect stale decisions, and do not establish reviewer identity or entailment.
"""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'G4_rc9_v1'))
from revision9 import GuardedGraph9
from graph9 import fmt, sha, _groups


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def fp(v):
    return sha(fmt(v))


def normal(groups):
    return sorted({tuple(sorted(group)) for group in _groups(groups)})


def clean(row):
    # The information author cannot supply their own exception or ruling.
    return {k:v for k,v in row.items() if k not in
            ('prior_requires', 'rule_review', 'review_ticket', 'action_hold',
             'action_release', 'verified_by')}


_NEG = re.compile(r'\b(?:ruled out|unrelated|withdrawn|retracted|erroneous|invalidate[ds]?|superseded)\b|撤回|废止|已排除|作废', re.I)
_NUMBER = re.compile(r'(?<!\d)\d{5}(?!\d)')


def adverse(text):
    denied = r"(?:\b(?:never|not|cannot|can't|hasn't|wasn't|isn't|no longer)\s+(?:been |be |yet |being )*|(?:未|没|没有|并非|不得|不能)(?:被|曾|予以)?)$"
    return any(not re.search(denied, text[:m.start()],re.I) for m in _NEG.finditer(text))


def explicit_notices(doc):
    """Only an explicit shared reference in title and paragraph initiates
    review. The underlying observation is never revoked by this heuristic."""
    if not adverse(doc['title']):
        return set()
    targets = set(_NUMBER.findall(doc['title']))
    return {x for para in re.split(r'\n\s*\n', doc['body']) if adverse(para)
            for x in _NUMBER.findall(para) if x in targets and x!=doc['id']}


class Guard10(GuardedGraph9):
    def __init__(self):
        super().__init__()
        self._notices = defaultdict(set)
        self._external_origins = set()
        self._prior_due = None
        self._actions = {}
        self._imported = set()
        self._confirmed = {}
        self._holding = {}
        self._auto = set()

    def _index(self, patch):
        k = patch['key'][1]
        if self._prior_due is not None:
            self._prior_due[k] = k in self.pending or k in self._actions
        super()._index(patch)
        data = patch['after']['value']
        if data.get('action_hold') and patch['after']['status']!='revoked':
            self._actions[k] = data['action_hold']
        else:
            self._actions.pop(k, None)

    def due(self):
        """One list for open knowledge and action-only work, independent of files."""
        return {k:dict(fact=self.pending.get(k), action=sorted(self._actions.get(k, ())))
                for k in sorted(self.pending.keys() | self._actions.keys())}

    def _prepare(self, rows, rules):
        batch = super()._prepare(rows, rules)
        for k, d in batch.items():
            old = self.net.fields.get(('claim',k),{}).get('value')
            if k in self._auto:  # Adding a review marker must not refresh a proof.
                d = batch[k] = deepcopy(old)
                d['row']['use'] = ''
            if k in self._holding:
                d['action_hold'] = self._holding[k]
                d['past_use'] = (old or {}).get('past_use') or (old or {}).get('row',{}).get('use','')
            if k in self._confirmed:
                d['audit'] = self._confirmed[k]
                continue
            r = d['row']
            if old is None:
                continue
            prior = old['row']
            flags = set(old.get('guard', ()))
            if old.get('review') or d.get('review'):
                flags.add('premises changed')
            if prior['scope'] != r['scope']:
                flags.add('scope changed')
            if r['state'] in ('valid','future'):
                if prior['state']=='revoked':
                    flags.add('reactivation')
                if prior['state']=='pending':
                    flags.add('proposal was on hold')
                if not prior['pins']:
                    flags.add('missing evidence')
                same_pins = prior['pins']==r['pins']
                if same_pins and (r['text']!=prior['text'] or (k not in self._holding and r['use']!=prior['use'])):
                    flags.add('same anchors changed meaning')
                # Repeating a child's claim cannot silently rebind its premise
                # to a new value, even in the same batch as an upstream change.
                if normal(old['groups'])==normal(d['groups']):
                    d['expect'] = deepcopy(old['expect'])
                    if prior.get('reads',{})!=r.get('reads',{}):
                        flags.add('monitored fields changed')
            if flags:
                d['guard'] = sorted(flags)
            if old.get('audit') and not flags and self._same_target(prior,r):
                d['audit']=old['audit']
        return batch

    def _allowed(self, epoch, data):
        state, reason=super()._allowed(epoch,data)
        if data.get('guard') and state!='revoked':
            return 'pending', ', '.join(data['guard'])
        return state, reason

    def _ground(self,data,eligible):
        # A suspended recommendation invalidates a use-reading support group,
        # not a measurement-only group or an independently sufficient substitute.
        need_filter = self._actions or self._holding
        if not need_filter:
            return super()._ground(data,eligible)
        masked = dict(data)
        usable = set(eligible)
        for k in eligible:
            d=data[k]
            if not d['groups']:continue
            def blocked(p):
                item=data.get(p)
                held=item.get('action_hold') if item is not None else self._actions.get(p)
                return held and 'use' in d['row'].get('reads',{}).get(p,('text','use','purposes'))
            good=[group for group in d['groups'] if not any(blocked(p) for p in group)]
            if not good:
                usable.discard(k)
            elif len(good)!=len(d['groups']):
                masked[k]=dict(d,groups=good)
        return super()._ground(masked,usable)

    @staticmethod
    def _same_target(before,after):
        return all(before.get(k)==after.get(k) for k in ('text','scope','use','pins','purposes'))

    def _alias_delta(self,docs):
        # Match Archive.receive without mutating the live archive. Collapse a
        # newly observed exact reprint before applying an adverse notice.
        aliases={}
        found={}
        extra={d['origin'] for d in docs if d.get('origin') and d['origin']!=d['id']}
        if not extra and not self._external_origins:return aliases
        for d in docs:
            sid=d['id']
            origin=d.get('origin') or sid
            if origin not in extra and origin not in self._external_origins:continue
            pair=(origin,sha(fmt([d['title'],d['body']])))
            canonical=self.bank.origin.get(pair,found.setdefault(pair,sid))
            if canonical!=sid:aliases[sid]=canonical
        return aliases

    def _sources(self, docs):
        indexed={}
        for doc in docs:
            sid=doc['id']
            check(sid not in indexed,'duplicate archive key')
            if sid in self.bank.docs:
                check(self._origins[sid] == (doc.get('origin') or sid),'origin changed')
            indexed[sid]=doc
        return indexed

    def request(self, epoch, docs, rows, rules, key):
        """Read only the exact proposed locations. Bind old state, alternatives,
        upstream changes (including in this delta), adverse notices and clock."""
        check(epoch>=self.epoch and key in rows,'review target')
        docs_by_id=self._sources(docs)
        aliases=self._alias_delta(docs_by_id.values())
        def canonical_of(s):
            return aliases.get(s,self.bank.alias.get(s,s))
        @lru_cache(maxsize=None)
        def source(s):
            canonical=self.bank.alias.get(s,s)
            if s in docs_by_id:
                d=docs_by_id[s]
                v=sha(fmt([d['title'],d['body']]))
                item=dict(body=d['body'],at=d['utc'],version=v,origin=d.get('origin') or s)
                if canonical in self.bank.docs:
                    check(self.bank.docs[canonical]['version']==v,'conflicting source version')
            else:
                check(canonical in self.bank.docs,'missing source')
                item=dict(self.bank.docs[canonical],origin=self._origins[canonical])
                check(item['version']==sha(fmt([item['title'],item['body']])),'source drift')
            check(item['at']<=epoch,'future evidence')
            return item
        proposal=clean(rows[key])
        group=rules.get(key,[])
        excerpts={}
        for sid,ns in proposal['pins'].items():
            item=source(sid)
            body=item['body'].splitlines()
            check(ns and all(type(i) is int and 1<=i<=len(body) for i in ns),'bad anchor')
            check(any(body[i-1].strip() for i in ns),'empty anchor')
            excerpts[sid]=dict(version=item['version'], at=item['at'], origin=item['origin'],
                               lines=[[i,body[i-1]] for i in sorted(set(ns))])
        check(excerpts and proposal['state']=='valid','review requires a supported proposal')
        # Bind all proposed ancestors and current graph records. No unrelated
        # archival bodies, old full ledger or target labels enter this read.
        pending=[key]
        touched={}
        while pending:
            k=pending.pop()
            if k in touched:continue
            previous=self.net.fields.get(('claim',k))
            new=clean(rows[k]) if k in rows else None
            groups=rules.get(k,[]) if k in rows else self.rules.get(k,[])
            touched[k]=dict(prior=fp(previous),new=fp(new),groups=groups,
                versions={s:[v['origin'],v['at'],v['version']] for s in (new or self.table.get(k,{})).get('pins',{}) for v in [source(s)]})
            for g in [*groups,*self.rules.get(k,[])]:pending.extend(g)
        targets=set(proposal['pins'])|set(self.table.get(key,{}).get('pins',{}))
        targets={canonical_of(i) for i in targets}
        notice_ids=set(self._actions.get(key,()))
        for alias,canonical in aliases.items():
            if canonical in targets:notice_ids.update(self._notices.get(alias,()))
        for sid in targets:notice_ids.update(self._notices.get(sid,()))
        for d in docs_by_id.values():
            if targets&{canonical_of(x) for x in explicit_notices(d)}:notice_ids.add(canonical_of(d['id']))
        request=dict(epoch=epoch, key=key, proposal=proposal, prior_groups=self.rules.get(key,[]),
                     proposed_groups=group, ancestors=touched, excerpts=excerpts,
                     notices={i:source(i)['version'] for i in sorted(notice_ids)})
        return deepcopy(dict(request,ticket=fp(request)))

    def reviewed_advance(self,epoch,docs,rows,rules,decisions):
        """Only externally adjudicated ratings can promote a held proposal."""
        docs=list(docs)
        confirmed={}
        for judgment in decisions:
            key=judgment['key']
            check(key not in confirmed and judgment.get('decision')=='supported','duplicate/negative review')
            check(all(isinstance(judgment.get(f),str) and judgment[f].strip()
                      for f in ('reason','reviewer','ticket')),'unattributed decision')
            ref=self.request(epoch,docs,rows,rules,key)
            check(ref['ticket']==judgment['ticket'],'decision drift')
            confirmed[key]={f:judgment[f] for f in ('reason','reviewer','ticket')}
            confirmed[key]['notices']=ref['notices']
            if ref['notices']:
                check(judgment.get('notices')==ref['notices'],'adverse evidence unresolved')
        return self._advance(epoch,docs,rows,rules,confirmed)

    def advance(self,epoch,docs,rows,rules):
        return self._advance(epoch,list(docs),rows,rules,{})

    def _advance(self,epoch,docs,rows,rules,confirmed):
        self._sources(docs)
        prior_due={}
        fresh={k:clean(r) for k,r in rows.items()}
        groups=deepcopy(rules)
        for k,v in confirmed.items():
            fresh[k].update(rule_review=v['reason'],prior_requires=self.rules.get(k,[]))
        # Only new explicit notices and the active subscriptions they affect.
        added=defaultdict(set)
        aliases=self._alias_delta(docs)
        def canonical_of(s):
            return aliases.get(s,self.bank.alias.get(s,s))
        for alias,canonical in aliases.items():
            if self._notices.get(alias):added[canonical].update(self._notices[alias])
        for doc in docs:
            for i in explicit_notices(doc):
                added[canonical_of(i)].add(canonical_of(doc['id']))
        targets=set(fresh)|self._imported
        for sid in added:
            targets.update(k for kind,k in self.net.links.get(('source',sid),{})
                           if kind=='claim' and sid in self.table[k]['pins'])
        auto=set()
        holding={}
        for k in sorted(targets):
            r=fresh.get(k,self.table.get(k,{}))
            old=self.net.fields.get(('claim',k),{}).get('value',{})
            if k in confirmed or r.get('state')=='revoked':
                continue
            alerts=set(self._actions.get(k,()))
            approved=set(old.get('audit',{}).get('notices',{}))
            for sid in r.get('pins',{}):
                i=canonical_of(sid)
                alerts.update(set(self._notices.get(i,()))|added.get(i,set()))
            if self._same_target(old.get('row',{}),r):
                alerts-=approved
            if not alerts or (not r.get('use') and k not in self._actions):
                continue
            if k not in fresh:
                if alerts==set(self._actions.get(k,())):continue
                auto.add(k)
                fresh[k]=clean(old['row'])
                groups[k]=self.rules[k]
            fresh[k]['use']=''
            holding[k]=sorted(alerts)
        self._prior_due=prior_due
        self._holding=holding
        self._confirmed=confirmed
        self._auto=auto
        try:
            result=super().advance(epoch,docs,fresh,groups)
        finally:
            self._holding={};self._confirmed={};self._auto=set()
            self._prior_due=None
        self._external_origins.update(d['origin'] for d in docs if d.get('origin') and d['origin']!=d['id'])
        self._imported.clear()
        for i,ids in added.items():self._notices[i].update(ids)
        current_due={k for k in prior_due if k in self.pending or k in self._actions}
        prior_due={k for k,was_open in prior_due.items() if was_open}
        result.update(due_opened=sorted(current_due-prior_due),due_closed=sorted(prior_due-current_due))
        return result

    def resolve(self,key,purpose):
        answer=super().resolve(key,purpose)
        answer.update(fact_state=self.table[key]['state'],action_review=sorted(self._actions.get(key,())))
        if answer['action_review']:answer['use']=''
        return answer

    @classmethod
    def restore(cls,snapshot):
        graph=super().restore(snapshot)
        graph._external_origins={o for sid,o in graph._origins.items() if sid!=o}
        for i,item in graph.bank.docs.items():
            check(item['version']==sha(fmt([item['title'],item['body']])) and item['at']<=graph.epoch,'invalid archive')
            for s in explicit_notices(dict(item,id=i)):
                graph._notices[graph.bank.alias.get(s,s)].add(i)
        for sid in graph._notices:
            for kind,k in graph.net.links.get(('source',sid),{}):
                if kind=='claim' and sid in graph.table[k]['pins'] and k not in graph._actions:
                    graph._imported.add(k)
        if graph._imported:
            # Upgrade rc9 snapshots in memory. Skip a commit for an already
            # reviewed notice or a record with no prospective recommendation.
            graph._imported={k for k in graph._imported if graph.table[k]['state']!='revoked' and graph.table[k]['use'] and
                any(set(graph._notices.get(sid,()))-set(graph.net.fields['claim',k]['value'].get('audit',{}).get('notices',{}))
                    for sid in graph.table[k]['pins'])}
            if graph._imported:graph.advance(graph.epoch,[],{},{})
        return graph
