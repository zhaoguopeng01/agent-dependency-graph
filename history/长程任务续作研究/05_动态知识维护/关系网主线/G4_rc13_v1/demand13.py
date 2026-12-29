"""Scoped lookup of old evidence. Candidate receipts never grant a use."""
from copy import deepcopy
from collections import defaultdict
import re

from local13 import fmt, fp, require, tokens
from gate12 import text, assert_actor
from guard10 import adverse, explicit_notices
from evidence12 import augment, merge_lines
from graph9 import _stamp


def _targets(sid, doc):
    found = explicit_notices(dict(doc, id=sid))
    if adverse(doc['title']) and adverse(doc['body']):
        found |= set(re.findall(r'(?<!\w)\d{5}(?!\w)', doc['title'])) - {sid}
    return found


class DemandGateMixin:
    """Replay a notice that predates registration of a new use-specific witness."""
    def __init__(self):
        super().__init__()
        self._indexed_docs = self.bank.docs
        self._prior_notices = defaultdict(set)

    def _notice(self, sid):
        super()._notice(sid)
        if self._indexed_docs is self.bank.docs:
            for ref in _targets(sid, self.bank.docs[sid]):
                self._prior_notices[ref].add(sid)
        # A newly received alias can identify the target of an older notice.
        for key in self.book['watch'].get(sid, ()):
            for notice in self._prior_conflict(key, [sid]):
                alerts = self.book['alerts'].setdefault(key, [])
                if notice not in alerts:
                    self._expire(key)
                    alerts.append(notice)

    def _prior_conflict(self, key, pins):
        if not pins:
            return []
        # The archive replaces its docs mapping on cold restore. Rebuild this
        # derived cue index once, then extend it only for newly observed sources.
        if self._indexed_docs is not self.bank.docs:
            self._prior_notices = defaultdict(set)
            for sid, doc in self.bank.docs.items():
                for ref in _targets(sid, doc):
                    self._prior_notices[ref].add(sid)
            self._indexed_docs = self.bank.docs
        if getattr(self, '_alias_count', None) != len(self.bank.alias):
            # Alias assignments in this archive are append-only.
            self._aliases = defaultdict(set)
            for alias, canonical in self.bank.alias.items():
                self._aliases[canonical].add(alias)
            self._alias_count = len(self.bank.alias)
        targets = set(pins).union(*(self._aliases.get(s, ()) for s in pins))
        self._index_history()
        cleared = self._cleared_notices.get(key, ())
        return sorted({notice for s in targets for notice in self._prior_notices.get(s, ())
                       if (s, notice) not in cleared})

    def _index_history(self):
        if getattr(self, '_hist_journal', None) is not self.book['events']:
            self._hist_journal = self.book['events']
            self._hist_seen = 0
            self._hist_open = defaultdict(dict)
            self._cleared_notices = defaultdict(set)
        for ev in self._hist_journal[self._hist_seen:]:
            if ev['kind'] == 'notice review reset':
                for key in ev['keys']:
                    self._cleared_notices.pop(key, None)
            if ev['kind'] == 'notice targets checked':
                self._cleared_notices[ev['key']].update((s, notice) for s, notice in ev['checked'])
            if ev['kind'] == 'history':
                queue = self._hist_open[ev['key'], ev['purpose']]
                at = ev['name'], ev['target']
                if ev.get('carried'):
                    old = ev['carried']
                    prior = queue.pop((old['name'], old['target']), None)
                    require(prior and prior['ticket'] == old['ticket'], 'broken gap continuity')
                if ev['decision'] == 'unknown':
                    queue[at] = ev
                else:
                    queue.pop(at, None)
        self._hist_seen = len(self._hist_journal)

    def _open_history(self, key, purpose):
        self._index_history()
        return self._hist_open.get((key, purpose), {})

    def request_use(self, key, purpose, *, extra=None, limit=16384):
        require(not self._open_history(key, purpose), 'open historical question')
        q = super().request_use(key, purpose, extra=extra, limit=limit)
        require(not self._prior_conflict(key, q['pins']), 'unresolved earlier withdrawal')
        return q

    def plan_checks(self, purpose, changed, *, requested=()):
        plan = super().plan_checks(purpose, changed, requested=requested)
        # Keep the plan executable. A use assessment cannot discharge a history
        # gap or resolve an earlier contrary source.
        offered = []
        for k in plan['check']:
            sources = (self.table[k]['pins'].keys() | self.book['must'].get(k, {}).keys() |
                       self.book['supplements'].get(k, {}).get(purpose, {}).keys())
            if self._open_history(k, purpose) or self._prior_conflict(k, sources):
                plan['waiting'].append(k)
            else:
                offered.append(k)
        return dict(plan, check=offered, waiting=sorted(plan['waiting']))

    def _eligible(self, k, p):
        if self._open_history(k, p):
            return None
        cert = super()._eligible(k, p)
        if cert and self._prior_conflict(k, cert['pins']):
            return None
        return cert


class Demand13Mixin:
    """Planning and history receipts on top of the active Network12 graph."""

    def plan_history(self, purpose, changed=(), *, requested=(), sources=()):
        """Only affected/requested work, its existing premises and one advisory hop."""
        g = self.g
        changed, requested = set(changed), set(requested)
        require(text(purpose) and (changed | requested) <= g.table.keys(), 'unknown history subject')
        for sid in sources:
            sid = g.bank.alias.get(sid, sid)
            require(sid in g.bank.docs, 'unknown historical source')
            changed.update(g.book['watch'].get(sid, ()))
            changed.update(k for kind, k in g.net.links.get(('source', sid), {})
                           if kind == 'claim' and sid in g.table[k]['pins'])
        direct = g.affected(keys=changed) | requested
        hinted = {m['downstream'] for m in self.impacts(changed) if m['downstream'] is not None}
        scope = direct | hinted
        queue = list(scope)
        while queue:
            k = queue.pop()
            for parent in g._info(k)['expect']:
                if parent in g.table and parent not in scope:
                    queue.append(parent)
                    scope.add(parent)
        check, unbound, reused, gaps = [], [], [], []
        for key in sorted(scope):
            for (name, target), ev in sorted(g._open_history(key, purpose).items()):
                gaps.append(dict(name=name, target=target, key=key, purpose=purpose,
                                 ticket=ev['ticket'], detached=(name,target) not in self.links.get(key, ()),
                                 can_authorize=False))
            if key not in hinted and key not in changed and g.resolve(key, purpose)['can_authorize']:
                reused.append(key)
                continue
            if not g.table[key]['use']:
                continue
            anchors = sorted(self.links.get(key, ()))
            if not anchors:
                unbound.append(key)
            for name, target in anchors:
                check.append(dict(key=key, name=name, target=target, purpose=purpose,
                                  hinted=key in hinted, can_authorize=False))
        return dict(check=check, unbound=unbound, reused=reused, gaps=gaps, visited=sorted(scope),
                    frontier=g.frontier() if g.book['pending'] else None, can_authorize=False)

    def history_read(self, name, target, purpose, *, extra=None, parents=None, carry=None, limit=4096):
        """One target. No scores, old model predictions, or pair enumeration.
        A reading without a claim binding can only produce text suggestions.
        extra names original lines. parents names independently necessary facts,
        required jointly in EVERY current alternative, not just for this purpose.
        carry is the ticket of a detached gap for this exact subject and purpose.
        """
        g = self.g
        draft, delta, _ = self._current(name)
        require(text(purpose) and type(limit) is int and limit >= 0 and
                any(x[0] == target for x in draft['parts']), 'invalid history request')
        key = draft['bindings'].get(target)
        extra = {} if extra is None else extra
        parents = [] if parents is None else parents
        require(type(extra) is dict and type(parents) is list and
                all(text(p) and p in g.table and p != key for p in parents) and
                len(parents) == len(set(parents)), 'invalid historical premise')
        require(key is not None or not (parents or extra), 'unbound history target')
        open_items = g._open_history(key, purpose)
        gap = open_items.get((name, target), {})
        if carry is not None:
            matches = [ev for location, ev in open_items.items() if ev['ticket'] == carry
                       and location not in self.links.get(key, ())]
            require(not gap and len(matches) == 1, 'attached, unrelated or stale historical gap')
            gap = matches[0]
        prior = {f:gap[f] for f in ('ticket', 'name', 'target', 'anchor', 'original', 'reason')} if gap else None
        # Never drop evidence on resubmission, even after a negative result.
        extra = merge_lines(gap.get('extra', {}), extra)
        parents = sorted(set(gap.get('parents', [])) | set(parents))
        header = dict(name=name, target=target, key=key, purpose=purpose, at=g.epoch,
                      draft_at=draft['at'], prior_gap=prior,
                      proposed_extra=extra, required_for_every_branch=parents)
        pins, rows = {}, {}
        if key is not None:
            old = g.book['supplements'].get(key, {}).get(purpose, {})
            pins = merge_lines(old, g.book['must'].get(key, {}), extra)
            g._excerpts(pins)
            pins = augment(g.table[key]['scope'], g.bank.docs, pins)
            # Only the proposed global change needs all old and new antecedents.
            queue = [key] + parents
            while queue:
                k = queue.pop()
                if k in rows:
                    continue
                require(k in g.table, 'missing premise')
                v = g._info(k)
                rows[k] = dict(row=g.table[k], groups=g.rules[k], expected=v['expect'])
                pins = merge_lines(pins, augment(g.table[k]['scope'], g.bank.docs, g.table[k]['pins']))
                if parents:
                    queue.extend(v['expect'])
            header['claims'] = rows
            header['unresolved'] = g.book['issues'].get(key, [])
            header['prior_notices'] = g._prior_conflict(key, pins)
        view = g._excerpts(pins)
        version = {i: v[:2] for i, v in view.items()}
        body = '\n'.join([fmt(header), fmt(draft['parts'])] + [v[2] for v in view.values()])
        n = tokens(body)
        over = n > limit
        mark = [draft['stamp'], delta['mark'], delta['observation'], self.outstanding[name]['seal12']]
        ticket = fp(['history.13', g._clock(), mark, header, version, pins, body])
        return dict(name=name, target=target, key=key, purpose=purpose, anchor=mark, carry=carry,
                    prior=None if over else deepcopy(prior),
                    extra={} if over else deepcopy(extra), parents=[] if over else parents,
                    text='' if over else body, versions={} if over else version,
                    pins={} if over else pins, ticket=None if over else ticket,
                    over=over, needed=n, tokens=0 if over else n, can_authorize=False)

    def _history_check(self, q):
        require(not q['over'] and q['ticket'] and
                fmt(q) == fmt(self.history_read(q['name'], q['target'], q['purpose'],
                                       extra=q['extra'], parents=q['parents'], carry=q['carry'], limit=q['needed'])),
                'stale or incomplete historical receipt')

    def history_hints(self, request, edges):
        """Validate returned locations. No change to the draft, claims or permissions."""
        self._history_check(request)
        d = self.drafts[request['name']]
        locations = {r[0] for r in d['parts']}
        active = {e['src'] for e in d['edges'] if e['dst'] == request['target']
                  and e['tier'] in ('priority', 'review')}
        out, seen = [], set()
        for e in edges:
            require(set(e) == {'src', 'dst', 'kind', 'basis'} and
                    e['dst'] == request['target'] and e['src'] in locations and e['src'] not in seen and
                    e['src'] != e['dst'] and text(e['basis']) and
                    e['kind'] in ('范围', '支撑', '操作前提', '指代'), 'invalid targeted hint')
            seen.add(e['src'])
            out.append(dict(e, key=request['key'], parent=d['bindings'].get(e['src']),
                            new=e['src'] not in active, ticket=request['ticket'], can_authorize=False))
        return out

    def _require_all(self, q, reviewer, reason):
        """Strengthen complete alternatives in the protected transaction. No other edits."""
        g, key, parents = self.g, q['key'], q['parents']
        require(not g.unsettled(), 'open source scope')
        row = deepcopy(g.table[key])
        groups = g.rules[key] or [[]]
        require(set(parents).isdisjoint(set().union(*groups)), 'existing premise')
        masks = row.setdefault('reads', {})
        for p in parents:
            masks.setdefault(p, ['text', 'pins', 'purposes'])
            require({'text', 'pins'} <= set(masks[p]) and 'use' not in masks[p], 'not a factual read')
        require('reads' not in g.table[key] or masks == g.table[key]['reads'],
                'protected read mask requires a separately versioned fact')
        # Do not let changing one rule silently rebind a stale old alternative.
        todo, checked = [key] + parents, set()
        while todo:
            k = todo.pop()
            if k in checked:
                continue
            checked.add(k)
            v = g._info(k)
            require(g.inspect_fact(k, q['purpose'])['state'] == 'valid' and
                    not g._actions.get(k) and not g.book['alerts'].get(k) and
                    not g._prior_conflict(k, g.table[k]['pins']), 'unavailable historical fact')
            for p, expected in v['expect'].items():
                fields = v['row'].get('reads', {}).get(p, ['text', 'use', 'purposes'])
                require(p != key and p in g.table and expected == _stamp(g.table[p], fields),
                        'cycle or stale historical premise')
                todo.append(p)
        args = (g.epoch, [], {key: row}, {key: [group + parents for group in groups]})
        fact = g.request(*args, key)
        require(not fact['notices'], 'opposing factual evidence')
        decision = dict(key=key, decision='supported', ticket=fact['ticket'],
                        reviewer=reviewer, reason=reason)
        g.reviewed_advance(*args, [decision])
        return fact['ticket']

    def review_history(self, request, *, reviewer, reason, decision):
        """Trusted, independent disposition. Even a relevant finding needs a new use review."""
        assert_actor(reviewer, reason)
        q, g = request, self.g
        self._history_check(q)
        k, p = q['key'], q['purpose']
        require(k in g.table and decision in ('relevant', 'unknown', 'irrelevant'),
                'unbound or unknown historical decision')
        require(decision == 'unknown' or (not g.book['pending'] and k not in g.unsettled()),
                'resolve source scope first')
        requested = decision
        fact_ticket, alerts = None, []
        if decision == 'relevant':
            require(q['extra'] or q['parents'], 'no historical evidence specified')
            require(g.inspect_fact(k, p)['state'] == 'valid' and
                    not g._actions.get(k) and not g.book['alerts'].get(k), 'unavailable target')
            alerts = g._prior_conflict(k, q['extra'])
            if alerts:
                # Prior withdrawals precede subscription. Re-enter scope and alert
                # review, preserving the gap, without registering a factual premise.
                decision = 'unknown'
                pending = g.book['alerts'].setdefault(k, [])
                for sid in alerts:
                    if sid not in pending:
                        pending.append(sid)
                    g._park(k, sid)
                g._expire(k)
            elif q['parents']:
                fact_ticket = self._require_all(q, reviewer, reason)
        if decision == 'relevant' and q['extra']:
            by_purpose = g.book['supplements'].setdefault(k, {})
            addons = augment(g.table[k]['scope'], g.bank.docs, q['extra'])
            by_purpose[p] = merge_lines(by_purpose.get(p, {}), addons)
            for sid in addons:
                subscribers = g.book['watch'].setdefault(sid, [])
                if k not in subscribers:
                    subscribers.append(k)
        if decision != 'irrelevant':
            g.book['cert'].get(k, {}).pop(p, None)
        original = next(line for loc, line, _ in self.drafts[q['name']]['parts'] if loc == q['target'])
        g._event('history', name=q['name'], target=q['target'], key=k, purpose=p, anchor=q['anchor'],
                 original=original, carried=q['prior'] if q['carry'] is not None else None,
                 versions=q['versions'], lines=q['pins'], extra=q['extra'], parents=q['parents'],
                 decision=decision, requested=requested, notices=alerts,
                 reviewer=reviewer, reason=reason, ticket=q['ticket'], fact_ticket=fact_ticket)
        return dict(key=k, purpose=p, decision=decision, notices=alerts, fact_ticket=fact_ticket,
                    affected=sorted(g.affected(keys=[k])) if decision != 'irrelevant' else [],
                    seq=g.book['seq'], can_authorize=False)
