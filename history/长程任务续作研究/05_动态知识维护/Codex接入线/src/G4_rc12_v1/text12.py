"""Document review only. State changes and panel disputes have separate lifetimes.
No task inputs, reference judgments, scoring modules or inference clients here.
"""
from copy import deepcopy
from collections import defaultdict
import re
from local12 import fp, fmt, require, tokens
from network11 import Network11, merge, candidate_receipt
from graph10 import Network10, alignment, bound_receipt
from clause10 import ClauseEvidenceIndex
from disagreement11 import states
from structure11 import HEADING, CONTROL, _read, conflict, suggest as _suggest11
from relations6 import controlled

# A narrowly recognized first-line title is a document-level scope. Markdown
# headings end at the next heading of equal or higher rank, including neutral ones.
_TITLE = re.compile(r'^[^。；！？\n]{1,80}[（(](?:仅供内部(?:使用)?|仅限内部(?:使用)?|'
                    r'不对外|内部使用|对外发布|internal only)[）)]$', re.I)
_AUDIENCE = re.compile(r'仅供内部|仅限内部|内部|对外|公开稿|internal only|external only', re.I)

def section_scopes(parts):
    units = _read(parts)
    sections, stack = [], []
    for i, u in enumerate(units):
        heading = HEADING.match(u.raw)
        bare = i == 0 and not u.bullet and _TITLE.fullmatch(u.plain)
        if heading or bare:
            level = len(heading[1]) if heading else 0
            while stack and stack[-1]['level'] >= level:
                stack.pop()['stop'] = i
            if CONTROL.search(u.raw) or _AUDIENCE.search(u.raw) or controlled(u.raw):
                record = dict(heading=u.key, text=u.raw, level=level, start=i+1,
                              stop=len(units), conflicts=[], can_authorize=False)
                sections.append(record)
                # Keep conflicting boundaries visible. No rule decides which
                # audience prevails or whether an individual statement is true.
                for owner in stack:
                    if conflict(owner['text'], u.raw):
                        owner['conflicts'].append(u.key)
                stack.append(record)
        else:
            for owner in stack:
                if conflict(owner['text'], u.raw):
                    owner['conflicts'].append(u.key)
    return sections

def _broadcast(e):
    why = e['reason']
    return (set(why) == {'rule'} and bool(why['rule']) and
            all(r[0] == '标题限制' for r in why['rule']))

class _SectionIndex(ClauseEvidenceIndex):
    method = '12.1'
    def build(self, frames, semantic, available):
        # rc6 also attaches some headings to the first sentence or an action.
        # Preserve independent named links, semantic readings and reverse uses.
        edges = super().build(frames, semantic, available)
        return [e for e in edges if not _broadcast(e)]

def _index(parts, edges):
    sections = section_scopes(parts)
    heads = {s['heading'] for s in sections}
    seen = {(e['src'], e['dst']) for e in edges}
    candidates = [dict(e, can_authorize=False) for e in _suggest11(parts)
                  if (e['src'], e['dst']) not in seen and
                  not (e['src'] in heads and e['kind'] == '范围')]
    return sections, candidates

def suggest(parts):
    """Standalone four-field structural suggestions. Read scopes separately."""
    _, candidates = _index(list(parts), [])
    return [{k:v for k,v in e.items() if k != 'can_authorize'} for e in candidates]

def _review_queue(old, now, mark, version, observation, panel):
    """Keep a direction's unexamined history even if it later disappears.
    A change of source or claim binding retires the entire old queue.
    """
    prior = {(a,b):v for a,b,v in old.get('last', [])}
    queue, retired = {}, []
    if old and old['mark'] != mark:
        retired = deepcopy(old['queue'])
    elif old:
        for item in old['queue']:
            queue[item['kind'], item['reason'], item['src'], item['dst']] = deepcopy(item)
        for a,b in sorted(prior.keys() | now.keys()):
            was, current = prior.get((a,b)), now.get((a,b))
            if was == current:
                continue
            obj = queue.setdefault(('drift','state changed',a,b), dict(
                kind='drift', reason='state changed', src=a, dst=b,
                changes=[], can_authorize=False))
            obj['changes'].append([old['version'], version, was, current])
    if panel is not None and panel['disputed']:
        # Includes first observation, absent/unchanged edges and directions
        # independently proposed by a rule. Abstentions are not negative votes.
        voters = [(r['method'], r['stamp'],
                   {(e['src'],e['dst']):[e['kind'],e['basis']] for e in r['edges']})
                  for r in panel['panel']]
        for d in panel['disputed']:
            a,b = d['src'], d['dst']
            reason = d.get('reason', 'below threshold')
            obj = queue.setdefault(('panel',reason,a,b), dict(
                kind='panel', reason=reason, src=a, dst=b, changes=[], can_authorize=False))
            ballots = [[method, stamp, votes.get((a,b))] for method,stamp,votes in voters]
            obj['changes'].append(dict(observation=observation, version=version,
                threshold=panel['threshold'], votes=d.get('votes',{}), ballots=ballots))
    return dict(last=[[a,b,v] for (a,b),v in sorted(now.items())], version=version,
                mark=mark, observation=observation, queue=list(queue.values())), retired

def _seal(draft, delta, audit):
    return fp([audit, {k:v for k,v in draft.items() if k != 'receipt'},
               getattr(draft['receipt'], 'receipt', None), delta])

def _packet(body, limit, items, stamp):
    require(type(limit) is int and limit >= 0, 'invalid budget')
    size = tokens(body)
    over = size > limit
    return dict(count=len(items), items=[] if over else deepcopy(items),
                ticket=None if over or not items else fp([stamp, body, items]),
                over=over, needed=size, tokens=0 if over else size,
                text='' if over else body, can_authorize=False)

class Text12(Network11):
    def __init__(self, g=None, d=None):
        super().__init__(g,d)
        self.text = _SectionIndex()

    def extract(self, name, at, parts, receipts, *, threshold=1, bindings=None):
        parts, receipts = deepcopy(list(parts)), deepcopy(list(receipts))
        eligible, disputed = merge(parts, receipts, threshold)
        receipts.sort(key=lambda r:r['method'])
        panel = dict(panel=receipts, receipts=sorted(r['stamp'] for r in receipts),
                     threshold=threshold, disputed=disputed)
        callback = bound_receipt([tuple(row[:3]) for row in alignment(parts)], eligible)
        # Bind losing ballots and empty results even when the merged edges match.
        method = fp([panel['receipts'], threshold])
        return self._observe(name, at, parts, callback, method, bindings, panel)

    def observe(self, name, at, parts, semantic=None, extractor='none', bindings=None):
        return self._observe(name, at, list(parts), semantic, extractor, bindings, None)

    def _observe(self, name, at, parts, semantic, extractor, bindings, panel):
        _read(parts)
        before = self.outstanding.get(name, {})
        old = before.get('drift', {})
        observation = old.get('observation', 0) + 1
        prior = self.drafts.get(name)
        if prior:
            self._current(name)
            if semantic is None and prior['receipt'] is not None and prior['coords'] == alignment(parts):
                require(fp(parts) == fp(prior['parts']), 'line break changed, fresh reading required')
        # Network11 would downgrade some priorities and conflate equal cache
        # hits. Start at the shared document transaction, then track both queues.
        result = Network10.observe(self, name, at, parts, semantic, extractor, bindings)
        draft, out = self.drafts[name], self.outstanding[name]
        # Coordinates may ignore the first newline or a bullet line break.
        # The exact input still participates in the review identity.
        draft['parts'] = deepcopy(parts)
        mark = fp([parts, draft['bindings']])
        incoming = panel
        if panel is None:
            panel = dict(panel=[], receipts=[], threshold=None, disputed=[])
            if semantic is None and prior and prior['version'] == draft['version']:
                # An inherited reading supplies context, not another vote.
                panel = {k:deepcopy(before['diagnostic'][k]) for k in panel}
                if old['mark'] != mark:
                    # Recheck existing disputes against the new claim bindings.
                    incoming = panel
        drift, retired = _review_queue(old, states(result), mark, result['version'], observation, incoming)
        sections, proposals = _index(parts, result['edges'])
        diagnostic = dict(panel, stamp=result['stamp'], observation=observation,
                          sections=sections, suggestions=proposals)
        out.update(drift=drift, diagnostic=diagnostic, seal12=_seal(draft,drift,diagnostic))
        for item in retired:
            key = fp(['retired', name, observation, old['mark'], mark, item])
            self.backlog[key] = dict(name=name, reason='version changed',
                old=prior['stamp'], new=result['stamp'], prior_mark=old['mark'],
                anchors=[r for r in prior['coords'] if r[0] in (item['src'],item['dst'])],
                unresolved=item, can_authorize=False)
        return dict(result, diagnostic=deepcopy(diagnostic))

    def _current(self, name):
        draft = self.drafts[name]
        out = self.outstanding[name]
        delta, audit = out['drift'], out['diagnostic']
        require(delta['version'] == draft['version'] and
                delta['mark'] == fp([draft['parts'],draft['bindings']]) and
                delta['observation'] == audit['observation'] and
                audit['stamp'] == draft['stamp'] == out['new'] and
                out['seal12'] == _seal(draft,delta,audit), 'stale observation')
        return draft, delta, audit

    def _pending(self, name, current, graph=None):
        draft, delta, audit = current
        if not delta['queue']:
            return []
        # Derive tickets at read time. A graph commit invalidates old tickets
        # even if this document was not re-extracted. Closing a different item
        # does not invalidate independent decisions from the same reading.
        if graph is None:
            graph = self.g.snapshot()['sha']
        identity = fp(['text12', name, graph, self.g.epoch, audit,
            {k:v for k,v in draft.items() if k != 'receipt'},
            getattr(draft['receipt'], 'receipt', None),
            {k:v for k,v in delta.items() if k != 'queue'}])
        return [dict(item, ticket=fp([identity,item])) for item in delta['queue']]

    def record_review(self, name, ticket, reviewer, reason):
        require(all(isinstance(v,str) and v.strip() for v in (ticket,reviewer,reason))
                and name in self.outstanding and ticket not in self.closed, 'invalid decision')
        current = self._current(name)
        pending = self._pending(name, current)
        match = [i for i,item in enumerate(pending) if item['ticket'] == ticket]
        require(len(match) == 1, 'stale decision')
        i = match[0]
        draft, delta, audit = current
        self.closed[ticket] = dict(item=pending[i], at=draft['stamp'], reviewer=reviewer,
            reason=reason, observation=delta['observation'], receipts=list(audit['receipts']),
            can_authorize=False)
        delta['queue'].pop(i)
        self.outstanding[name]['seal12'] = _seal(draft,delta,audit)

    def discrepancy_read(self, name, limit=4096):
        current = self._current(name)
        draft, delta, _ = current
        items = self._pending(name, current)
        keys = {d[k] for d in items for k in ('src','dst')}
        lines = [r for r in draft['coords'] if r[0] in keys]
        summary = []
        for d in items:
            first, last = d['changes'][0], d['changes'][-1]
            if d['kind'] == 'drift':
                info = [first[2], last[3]]
            else:
                info = [last['threshold'], [[m,choice] for m,_,choice in last['ballots']]]
            summary.append([d['src'], d['dst'], d['reason'], len(d['changes']), info])
        body = '' if not items else ('分歧索引，须按原稿复查 '+delta['mark'][:16]+'\n'+
                                     fmt(summary)+'\n'+fmt(lines))
        return _packet(body, limit, items, draft['stamp'])

    def section_read(self, name, limit=4096):
        draft, _, diagnostic = self._current(name)
        items = diagnostic['sections']
        body = '' if not items else '章节范围，片段序号从零起，左闭右开。仅供复核。\n'+fmt(items)
        return _packet(body, limit, items, draft['stamp'])

    def impacts(self, changed):
        # Keep an occurrence distinct when a claim has multiple local anchors.
        pending, result, graph = {}, [], None
        for claim in sorted(self.g.affected(keys=tuple(changed))):
            for name, loc in sorted(self.links.get(claim, ())):
                draft = self.drafts[name]
                if name not in pending:
                    pending[name] = defaultdict(list)
                    if self.outstanding[name]['drift']['queue']:
                        if graph is None:
                            graph = self.g.snapshot()['sha']
                        for item in self._pending(name, self._current(name), graph):
                            pending[name][item['src']].append(item)
                active = {e['dst']:e['tier'] for e in draft['edges'] if e['src'] == loc}
                tiers = {k:t for k,t in active.items() if t in ('priority','review')}
                for e in draft['history']:
                    if e['src'] == loc and e['dst'] not in active:
                        tiers[e['dst']] = 'review'
                alerts = defaultdict(list)
                for item in pending[name][loc]:
                    dst = item['dst']
                    tiers.setdefault(dst, 'review')
                    alerts[dst].append(item['ticket'])
                for dst,tier in sorted(tiers.items()):
                    msg = dict(claim=claim, draft=name, stamp=draft['stamp'], src=loc,
                               target=dst, downstream=draft['bindings'].get(dst),
                               tier=tier, can_authorize=False)
                    if alerts[dst]:
                        msg.update(disagreement=alerts[dst][0], tickets=alerts[dst])
                    result.append(msg)
        return result

    def checkpoint(self):
        data = dict(version='G4-rc12-text', base=super().checkpoint()['data'])
        return dict(data=data, sha=fp(data))

    @classmethod
    def restore(cls, checkpoint):
        data = checkpoint['data']
        require(data['version'] == 'G4-rc12-text' and fp(data) == checkpoint['sha'],
                'damaged text12 checkpoint')
        base = data['base']
        obj = super().restore(dict(data=base, sha=fp(base)))
        for name in obj.drafts:
            obj._current(name)
        return obj
