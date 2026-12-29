"""G4-rc9. Incremental AB transactions, with projections evaluated when requested.

Input rows are model proposals. A valid location is not semantic authorization.
We check location, explicit authority, intervals and declared dependencies only.
Persistence is a cold checkpoint. Routine advances never replay old transactions.
"""
from collections import ChainMap, Counter, defaultdict
from copy import deepcopy
from pathlib import Path
import json
import sys

if sys.version_info[:2] == (3, 12):
    sys.path.insert(0, '/private/tmp/p2_django_meter_1219')
    import tiktoken  # Load the existing 3.12 wheel before codec8 imports the 3.13 path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'G4_rc8_v1'))
from maintain8 import UseNet, Archive, Network, WATCH, PREFIX, assess, fmt, sha, view


class LazyNet(UseNet):
    """rc8 cost8.Lazy semantics. Never store a second record for a simple use."""
    def commit(self):
        try:
            for k, r in self._edits.items():
                if k[1].startswith(PREFIX):
                    raise ValueError('reserved identifier')
                if any(self.bank.docs[s]['at'] > self._time for s in r['sources']):
                    raise ValueError('future source')
            return Network.commit(self)
        except Exception:
            if self._open:
                self.abort()
            raise

    def card(self, key, through=None):
        r = self.record(key) if through is None else self.at(key, through)
        return view(r) + list(self.policy(key, r)) if r else None


def _policy(k, rec):
    state = rec['status']
    return (rec['value']['row']['use'] if k[0] == 'claim' and state == 'valid' else '', state)


def _groups(raw):
    if not isinstance(raw, list):
        raise ValueError('requires must be an array')
    for group in raw:
        if not isinstance(group, list) or not group or not all(isinstance(x, str) and x.strip() for x in group):
            raise ValueError('empty or malformed proof')
    if any(len(set(g)) != len(g) for g in raw):
        raise ValueError('duplicate member within an AND group')
    return deepcopy(raw)


def _stamp(row, fields):
    if row is None:
        return None
    # Scope is always watched. Source-only changes refresh provenance without
    # invalidating the conclusion, unless the child explicitly reads the source.
    watch = set(fields) | {'scope'}
    if watch - {'text', 'scope', 'use', 'pins', 'evidence', 'purposes'}:
        raise ValueError('unknown monitored field')
    return sha(fmt({k: row.get(k) for k in watch}))


def _timed(row):
    return any(k in row for k in ('from', 'until', 'authority'))


class Graph9:
    def __init__(self):
        self.bank = Archive()
        self.net = LazyNet('observation', self.bank, _policy)
        self.epoch = ''
        self.table, self.rules, self.pending = {}, {}, {}
        self._timed = set()
        self._origins = {}
        self.cache, self._uses = {}, Counter()
        self.stats = Counter()

    def affected(self, sources=(), keys=()):
        """Reverse lookup via active source and premise edges, including old aliases."""
        out = set(keys)
        for sid in sources:
            src = self.bank.alias.get(sid, sid)
            for kind, k in self.net.links.get(('source', src), {}):
                if kind == 'claim' and src in self.table[k]['pins']:
                    out.add(k)
        todo = list(out)
        while todo:
            src = todo.pop()
            for kind, k in self.net.links.get(('claim', src), {}):
                if kind == 'claim' and k not in out and any(src in g for g in self.rules[k]):
                    out.add(k)
                    todo.append(k)
        return out

    def _row(self, k, raw):
        row = deepcopy(raw)
        if not k or k.startswith(PREFIX) or row['key'] != k:
            raise ValueError('bad claim key')
        if row['state'] not in {'valid', 'pending', 'revoked', 'future'}:
            raise ValueError('bad state')
        pins = {}
        for sid, lines in row['pins'].items():
            src = self.bank.alias.get(sid, sid)
            if src not in self.bank.docs or not lines:
                raise ValueError('unknown or missing anchor')
            doc = self.bank.docs[src]
            content = doc['body'].splitlines()
            if any(type(n) is not int or not 1 <= n <= len(content) for n in lines):
                raise ValueError('bad source location')
            if not any(content[n-1].strip() for n in lines):
                raise ValueError('blank source')
            pins[src] = sorted(set(pins.get(src, [])) | set(lines))
        row['pins'] = pins
        return row

    def _allowed(self, epoch, data):
        r = data['row']
        if r['state'] in ('revoked', 'pending'):
            return r['state'], 'explicit'
        if data['review']:
            return 'pending', 'review changed proof'
        if not r['pins'] or not r['scope'].strip() or not r['text'].strip():
            return 'pending', 'missing basis'
        if r.get('until') and epoch >= r['until']:
            return 'revoked', 'expired'
        if epoch < r.get('from', ''):
            return 'future', 'not effective'
        if r['state'] == 'future' and not r.get('from'):
            return 'future', 'no effective date'
        if 'authority' in r:
            auth = r['authority']
            claims, ids = [], set()
            for claim in auth['claims']:
                cid = claim['id']
                src = self.bank.alias.get(cid, cid)
                if cid in ids or src not in r['pins']:
                    raise ValueError('duplicate or unpinned authority')
                ids.add(cid)
                doc = self.bank.docs[src]
                # Canonical source identity, also covering different versions of a common origin.
                origin = self._origins[src]
                claims.append(dict(claim, origin=origin, seen=doc['at']))
            decision, status, _ = assess(epoch, r['scope'], claims, _groups(auth['groups']))
            if status != 'valid':
                return status, 'authority'
            if decision != r['text']:
                return 'pending', 'authority disagrees'
        return 'valid', ''

    def _prepare(self, rows, rules):
        proposed = {k: self._row(k, v) for k, v in rows.items()}
        allrows = ChainMap(proposed, self.table)
        fresh = {}
        for k, r in proposed.items():
            old = self.rules.get(k, [])
            groups = _groups(rules.get(k, []))
            # Never silently replace one asserted proof by a different one.
            changed = old and {frozenset(g) for g in groups} != {frozenset(g) for g in old}
            checked = (r.get('prior_requires') == old and isinstance(r.get('rule_review'), str)
                       and r['rule_review'].strip())
            review = bool(changed and not checked)
            if review:
                groups = deepcopy(old)
            expect = {}
            for parent in sorted({p for group in groups for p in group}):
                mask = r.get('reads', {}).get(parent, ['text', 'use', 'purposes'])
                if not mask or isinstance(mask, str):
                    raise ValueError('missing field mask')
                expect[parent] = _stamp(allrows.get(parent), mask)
            fresh[k] = dict(row=r, groups=groups, expect=expect, review=review)
            if review:
                fresh[k]['unconfirmed_groups'] = deepcopy(rules.get(k, []))
        return fresh

    def _ground(self, data, eligible):
        """Least grounded set. A cycle cannot license itself. Edges to unchanged
        boundary nodes read their verified state, without rebuilding their proofs."""
        waiting, need, layer, proved = defaultdict(list), {}, {}, {}

        def matches(p, child):
            if p in data:
                if p not in eligible:
                    return False
                row = data[p]['row']
            else:
                row = self.table.get(p)
                if not row or row['state'] != 'valid':
                    return False
            fields = child['row'].get('reads', {}).get(p, ['text', 'use', 'purposes'])
            return child['expect'][p] == _stamp(row, fields)

        for k in sorted(eligible):
            d = data[k]
            if not d['groups']:
                layer[k] = []
                continue
            for group in d['groups']:
                if not all(matches(p, d) for p in group):
                    continue
                remaining = [p for p in group if p in data]
                if not remaining:
                    layer.setdefault(k, []).append(group)
                    continue
                proof = (k, tuple(group))
                need[proof] = len(remaining)
                for p in remaining:
                    waiting[p].append(proof)
        while layer:
            upcoming = {}
            for k, choices in layer.items():
                proved[k] = min(choices, key=lambda g: (len(g), g)) if choices else []
                for proof in waiting[k]:
                    need[proof] -= 1
                    child, group = proof
                    if need[proof] == 0 and child not in proved and child not in layer:
                        upcoming.setdefault(child, []).append(list(group))
            layer = upcoming
        return proved

    def _evaluate(self, epoch, region, fresh):
        # All active downstream subscribers, including cycles, are inside region.
        def item(k):
            return fresh[k] if k in fresh else self.net.fields['claim', k]['value']
        data = {k: item(k) for k in sorted(region)}
        states = {k: self._allowed(epoch, d) for k, d in data.items()}
        eligible = {k for k, (state, _) in states.items() if state == 'valid'}
        support = self._ground(data, eligible)
        for k in eligible - support.keys():
            states[k] = 'pending', 'missing or changed premise'
        for k, d in data.items():
            status, reason = states[k]
            row = d['row']
            self.net.put(('claim', k), dict(d, reason=reason, support=support.get(k, [])),
                         row['pins'].keys(), status=status, scope=row['scope'])

    def _index(self, patch):
        k = patch['key'][1]
        r = patch['after']
        d = r['value']
        self.table[k] = dict(deepcopy(d['row']), state=r['status'])
        self.rules[k] = deepcopy(d['groups'])
        if r['status'] in ('pending', 'future'):
            self.pending[k] = d['reason']
        else:
            self.pending.pop(k, None)
        if _timed(d['row']):
            self._timed.add(k)
        else:
            self._timed.discard(k)

    def advance(self, epoch, docs, rows, rules):
        """UTC epochs must be uniformly formatted. Inputs are one observed delta."""
        if epoch < self.epoch or set(rules) - set(rows):
            raise ValueError('time reversed or detached dependency')
        inserted, aliases, clock = [], [], self.bank.clock
        self.net.begin('update/' + str(len(self.net.trace) + 1), epoch)
        try:
            for doc in docs:
                sid = doc['id']
                if doc['utc'] > epoch:
                    raise ValueError('future source')
                was_alias = sid in self.bank.alias
                if self.bank.receive(sid, doc['utc'], doc['title'], doc['body'], origin=doc.get('origin')):
                    inserted.append(sid)
                    self._origins[sid] = doc.get('origin') or sid
                    self.net.arrive('bulletin', sid)
                    self.net.put(('source', sid), self.bank.docs[sid]['version'], [sid], scope='原件')
                elif not was_alias and sid in self.bank.alias:
                    aliases.append(sid)
            fresh = self._prepare(rows, rules)
            region = self.affected((), set(rows) | self._timed)
            for k, d in fresh.items():
                for sid in d['row']['pins']:
                    self.net.link(('source', sid), ('claim', k), WATCH)
                for parent in d['expect']:
                    self.net.link(('claim', parent), ('claim', k), WATCH)
            self._evaluate(epoch, region, fresh)
            patches = self.net.commit()
        except Exception:
            if self.net._open:
                self.net.abort()
            for sid in aliases:
                self.bank.alias.pop(sid)
                self.bank.duplicates.pop(sid)
            for sid in inserted:
                self.bank.docs.pop(sid)
                self._origins.pop(sid)
            if inserted:
                self.bank.origin = {x: y for x, y in self.bank.origin.items() if y not in inserted}
            self.bank.clock = clock
            raise
        self.epoch = epoch
        changed, prior_pending = [], set(self.pending)
        for patch in patches:
            if patch['key'][0] == 'claim':
                self._index(patch)
                changed.append(patch['key'][1])
        stale = self.affected((), changed)
        for token in list(self._uses):
            if token[0] in stale:
                if self.cache.pop(token, None) is not None:
                    self.stats['invalidated'] += 1
                del self._uses[token]
        self.stats.update(updates=1, evaluated=len(region), changed=len(changed))
        return dict(changed=changed, evaluated=sorted(region),
                    opened=sorted(set(self.pending) - prior_pending),
                    closed=sorted(prior_pending - set(self.pending)))

    def resolve(self, key, purpose):
        """Lazy use and complete chosen proof, isolated by task context."""
        token = key, sha(fmt(purpose))
        self.stats['requests'] += 1
        if token in self.cache:
            self.stats['hits'] += 1
            return dict(deepcopy(self.cache[token]), hit=True)
        row = self.table[key]
        status = row['state']
        proof, support = [], []
        if status == 'valid':
            # Re-evaluate all applicable alternatives, even when the default
            # path is outside the purpose of this particular handover.
            todo, data, eligible = [key], {}, set()
            while todo:
                k = todo.pop()
                if k in data or k not in self.table:
                    continue
                data[k] = self.net.fields['claim', k]['value']
                r = self.table[k]
                if r['state'] != 'valid' or ('purposes' in r and purpose not in r['purposes']):
                    continue
                eligible.add(k)
                todo.extend(data[k]['expect'])
            self.stats['proof_visits'] += len(data)
            chosen = self._ground(data, eligible)
            if key not in chosen:
                status = 'pending'
            else:
                support = list(chosen[key])
                todo, seen = [key], set()
                while todo:
                    k = todo.pop()
                    if k in seen:
                        continue
                    seen.add(k)
                    r = self.table[k]
                    proof.append(dict(key=k, pins=deepcopy(r['pins']),
                                      versions={s: self.bank.docs[s]['version'] for s in r['pins']}))
                    todo.extend(reversed(chosen[k]))
        result = dict(key=key, state=status, use=row['use'] if status == 'valid' else '',
                      support=support, proof=proof, hit=False)
        # Query work proxy: traversed claims or multi-document source checks.
        # No memo for a simple lookup or a one-off task.
        if status == 'valid' and (len(data) >= 3 or sum(len(x['pins']) for x in proof) >= 3):
            self._uses[token] += 1
            if self._uses[token] >= 2:
                self.cache[token] = deepcopy(result)
                self.stats['stores'] += 1
        return result

    def snapshot(self):
        """One archive and one delta history. Cache is intentionally volatile."""
        body = dict(version=9, docs=self.bank.docs, origins=[[*k, v] for k, v in self.bank.origin.items()],
                    aliases=self.bank.alias, duplicates=self.bank.duplicates,
                    trace=self.net.trace)
        text = fmt(body)
        return dict(data=json.loads(text), sha=sha(text))

    @classmethod
    def restore(cls, snapshot):
        body = snapshot['data']
        if body['version'] != 9 or sha(fmt(body)) != snapshot['sha']:
            raise ValueError('checkpoint mismatch')
        g = cls()
        g.bank.docs = deepcopy(body['docs'])
        g.bank.alias = deepcopy(body['aliases'])
        g.bank.duplicates = {k: tuple(v) for k, v in body['duplicates'].items()}
        g.bank.origin = {(o, v): k for o, v, k in body['origins']}
        g._origins = {k: o for o, _, k in body['origins']}
        g.bank.clock = max((d['at'] for d in g.bank.docs.values()), default='')
        for event in deepcopy(body['trace']):
            if event['time'] < g.epoch:
                raise ValueError('unordered history')
            g.epoch = event['time']
            for p in event['patch']:
                k = p['key'] = tuple(p['key'])
                if g.net.fields.get(k) != p['before']:
                    raise ValueError('inconsistent history')
                g.net.fields[k] = p['after']
                if k[0] == 'claim':
                    g._index(p)
            g.net.seen.update(tuple(x) for x in event['sources'])
            g.net.trace.append(event)
        g.net.links.update(g.net.links_at(len(g.net.trace)))
        return g
