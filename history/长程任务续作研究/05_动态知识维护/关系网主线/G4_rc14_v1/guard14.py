"""Subscribe at registration and keep withdrawal evidence in point reads.

The review boundary and complete-proof budget remain those of the parent.
"""
from copy import copy

from local14 import require
from network13 import ScopeGraph
from network12 import Evidence12
from demand13 import _targets
from evidence12 import merge_lines
from lookup10 import _ranges
from files14 import FileGateMixin


class Graph14(FileGateMixin,ScopeGraph):
    def _notice(self, sid):
        # A new alias may identify a previously unseen target or be a verbatim
        # reprint of a cleared circular. Route both through the same per-target
        # clearance journal before expiring any certificate. On cold restore
        # _prior_conflict rebuilds the derived index on its first lookup.
        keys = set(self.book['watch'].get(sid, ()))
        for ref in _targets(sid, self.bank.docs[sid]):
            if self._indexed_docs is self.bank.docs:
                self._prior_notices[ref].add(sid)
            src = self.bank.alias.get(ref, ref)
            keys.update(self.book['watch'].get(src, ()))
            keys.update(k for kind, k in self.net.links.get(('source', src), {})
                        if kind == 'claim' and src in self.table[k]['pins'])
        self._late_facts(keys)

    def _subscribe14(self, key, sources):
        """Install reverse links before any use vote, replaying older notices."""
        watch, alerts = self.book['watch'], self.book['alerts']
        added = []
        for sid in sorted(sources):
            subscribers = watch.get(sid, [])
            if key not in subscribers:
                # Replace lists so an uncommitted bundle never mutates live ones.
                watch[sid] = [*subscribers, key]
                added.append(sid)
        queue = alerts.get(key, [])
        new = [i for i in self._prior_conflict(key, sources) if i not in queue]
        if new:
            self._expire(key)
            alerts[key] = [*queue, *new]
            for notice in new:
                self._park(key, notice)
        if added or new:
            self._event('required subscriptions', key=key, added=added, notices=new)

    def screen_changes(self, ticket, impact, *, reviewer, reason):
        result = super().screen_changes(ticket, impact, reviewer=reviewer, reason=reason)
        for key in sorted({k for targets in impact.values() for k in targets}):
            self._subscribe14(key, self.book['must'][key])
        return result

    def settle_scope(self, q, *, verdict, lines, reviewer, reason):
        key, sid = q['key'], q['sid']
        hold = self.holds.get(key, {}).get(sid, {})
        if verdict == 'corrected' and hold.get('stage') == 'fact':
            # A revoked status by itself says nothing about the disputed lines.
            # Both the amended record and the adjudication must identify them.
            required = set(hold['lines'])
            require(type(lines) is list and all(type(i) is int for i in lines) and
                    required.issubset(lines) and
                    required.issubset(self.table[key]['pins'].get(sid, ())),
                    'missing disputed lines')
        result = super().settle_scope(q, verdict=verdict, lines=lines,
                                      reviewer=reviewer, reason=reason)
        if verdict != 'unchanged':
            self._subscribe14(key, [sid])
        return result

    def settle_bundle(self, q, decisions, *, reviewer):
        # Bundle13 stages the other mutable maps and the individual holds.
        # Isolate the two new write sets as well, until all decisions succeed.
        view = copy(self)
        view.book = dict(self.book, watch=dict(self.book['watch']),
                         alerts=dict(self.book['alerts']))
        result = super(Graph14, view).settle_bundle(q, decisions, reviewer=reviewer)
        self.book, self.holds = view.book, view.holds
        return result

    def clear_alert(self, k, ticket, lines, *, reviewer, reason):
        super().clear_alert(k, ticket, lines, reviewer=reviewer, reason=reason)
        # Contrary originals become required evidence themselves. A prior
        # withdrawal of such a notice needs its own decision, even in a chain.
        self._subscribe14(k, lines)

    @classmethod
    def restore(cls, state):
        graph = super().restore(state)
        # rc13 may already be stuck after a withdrawal with no alert ticket.
        # Do not re-park a classified notice still waiting for clear_alert.
        for key, pins in sorted(graph.book['must'].items()):
            graph._subscribe14(key, pins)
        return graph


class Reader14(Evidence12):
    def _proof(self, z, k, purpose, scopes, checked):
        path, err = super()._proof(z, k, purpose, scopes, checked)
        if not path or path[0]['state'] != 'revoked':
            return path, err
        item, cited, hit = path
        # A revoked item has no positive use receipt. Merge before the parent
        # computes the budget, keeping the item held even if all lines fit.
        book = self.g.book
        required = merge_lines(book['must'].get(k, {}),
                               book['supplements'].get(k, {}).get(purpose, {}))
        for sid, (version, _, _) in self.g._excerpts(required).items():
            self._check(z, sid, version)
            require(version == self._seen[sid], 'stale withdrawal evidence')
        cited[k] = merge_lines(cited[k], required)
        item['evidence'][k] = {sid: _ranges(ns) for sid, ns in cited[k].items()}
        return (item, cited, hit), err
