"""Replay only prior proposals. No task, model, external reviewer or graph writes."""
from copy import deepcopy
from statistics import median
from time import process_time_ns
from local12 import HERE, P10, P11, fp, read, require, tokens, write
from plan12 import Layout12Mixin
from network11 import Network11
from graph10 import Network10
from checklayout11 import answers, evaluate, fixture
from audit10 import compare
from refill10 import replenish
import selective11 as parent
from selective12 import Review, rebuild_visible


class Offline12(Layout12Mixin, Network11):
    """Isolate the read path from unrelated changes in candidate extraction."""


def source(t):
    n, z = fixture(t)
    reader = Offline12(n.g, n.d)
    s = reader.prepare(z, 3)
    return reader, s, answers(t)


def _required(n, s, pages):
    # Each request can see earlier pages and all of its own page, never a later one.
    one = n.prepare(s.z, 1)
    merged = n.review(one, [sum(pages, [])])
    required = set(merged['substitutions'])
    for j, changes in enumerate(pages, 1):
        item = replenish(one, 1, changes, peers=sum(pages[:j], []))
        require(not item['invalid'] and not item['over'], 'failed full-view reference')
        required.update(item['pending'])
    require(sorted(required) == merged['held'] and not merged['unseen_or_invalid'],
            'a later page changes the reference')
    return required


def _physical(packet, r):
    """Recover the selected records from text, compare with original rows and lines."""
    require(not packet['over'] and not packet['unresolved'] and not packet['can_authorize']
            and packet['tokens'] == tokens(packet['text']), 'invalid read')
    groups, peers, old = parent._records(packet['text'], r.s.z)
    now = sum(groups, []) + peers
    active = set(packet['requested'])
    closure = set().union(*(r.reach[k] for k in active))
    require(active == {x[0].strip() for group in groups for x in group}
            and r.held == set(packet['held']) == active | set(packet['deferred'])
            and not active.intersection(packet['deferred']), 'lost obligation')
    fields = ('key', 'state', 'scope', 'text', 'use', 'evidence', 'requires')
    current = {k: [r.mapping[k][f] for f in fields] for k in closure if k in r.mapping}
    prior = {k: r.s.rows[k] for k in closure if k in r.s.rows}
    for rows, expected in [(now, current), (old, prior)]:
        require(len(rows) == len(expected) and
                {x[0].strip(): x for x in rows} == expected, 'changed review fields')
    adverse = set().union(*(r.notices[k] for k in closure))
    pins = set().union(*(r.direct[k] for k in closure))
    lines = {(i, j) for i, ns in packet['view'].items() for j in (ns or [])}
    require(lines == {(i, j) for i, j in pins if i not in adverse}
            and set(packet['adverse']) == adverse == {i for i, ns in packet['view'].items() if ns is None}
            and packet['text'].endswith(r.s.z.render(packet['view'])), 'missing evidence')


def _repeat(n, s, p, cold, r):
    each = {}
    grouped = []
    for k in cold['held']:
        item = n.reread(s, p, [k])
        _physical(item, r)
        each[k] = item['tokens']
    for group in cold['groups']:
        item = n.reread(s, p, group)
        _physical(item, r)
        grouped.append(dict(keys=group, tokens=item['tokens']))
    require(n.reread(s, p, cold['held']) == cold, 'union drift')
    return dict(single=each, single_median=median(each.values()), all_separate=sum(each.values()),
                groups=grouped, all_groups=sum(x['tokens'] for x in grouped), union=cold['tokens'])


def edited(pages, keys):
    q = deepcopy(pages)
    for page in q:
        for row in page:
            if row['key'].strip() in keys:
                row['use'] += '局部复核前暂缓引用。'
    return q


def _changes(n, s, p, cold, r):
    # Every trial starts again from the same complete cold packet.
    ctx = dict(reader='offline', generation=1)
    cache = n.retain(s, p, cold, **ctx)
    rows = []
    for k in cold['current']:
        q = edited(p, [k])
        affected = sorted(x for x in r.held if k in r.reach[x])
        full = n.review_read(s, q)
        local = n.reread(s, q, affected)
        patch = n.update_visible(s, q, cache, **ctx, visible=cold)
        _physical(local, Review(n, s, q))
        text = rebuild_visible(cold, patch['text'], s.z.words)
        require(patch['mode'] == 'patch' and not patch['can_authorize'] and
                patch['requested'] == affected and patch['held'] == full['held'] == cold['held']
                and text == full['text'] and fp(text) == patch['reconstructed']
                and tokens(patch['text']) == patch['tokens'], 'lossy change')
        rows.append(dict(key=k, held=k in r.held, recheck=affected, full=full['tokens'],
                         partial=local['tokens'], patch=patch['tokens'], target=fp(text)))
    def totals(items):
        numbers = {f: median(row[f] for row in items) for f in ('full', 'partial', 'patch')}
        return dict(count=len(items), marginal_median=numbers,
                    with_cold_median={f: v + cold['tokens'] for f, v in numbers.items()})
    stable = n.update_visible(s, p, cache, **ctx, visible=cold)
    require(stable['mode'] == 'unchanged' and stable['needed'] == 0 and
            not stable['can_authorize'] and stable['held'] == cold['held'], 'no change')
    return dict(edits=rows, held_only=totals([x for x in rows if x['held']]),
                all_visible=totals(rows), unchanged=stable['needed'])


def _counterexamples(n, s, p, cold):
    cache = n.retain(s, p, cold, reader='same', generation=1)
    old = parent.retain(n, s, p, cold, reader='same')
    q = edited(p, [cold['held'][0]])
    swap = deepcopy(q)
    swap[0][0], swap[0][1] = swap[0][1], swap[0][0]
    altered = deepcopy(q)
    hidden = next(x for page in altered for x in page if x['key'] not in cold['current'])
    hidden['text'] += '改动未入包提议。'
    out = {}
    for name, trial, opts in (
            ('reorder_and_use', swap, {}), ('hidden_and_use', altered, {}),
            ('generation', q, dict(generation=2)), ('reader', q, dict(reader='other')),
            ('missing', q, dict(visible=None)), ('truncated', q, dict(visible=dict(cold, text=cold['text'][:-1])))):
        args = dict(reader='same', generation=1, visible=cold)
        args.update(opts)
        current = n.update_visible(s, trial, cache, **args)
        previous = parent.update_visible(n, s, trial, old, reader=args['reader'], visible=args['visible'])
        require(current == dict(n.review_read(s, trial), mode='full'), 'missing fallback')
        if name in ('reorder_and_use', 'hidden_and_use', 'generation'):
            require(previous['mode'] == 'patch', 'parent counterexample changed')
        out[name] = dict(rc11=previous['mode'], rc12=current['mode'], needed=current['needed'])
    tiny = n.update_visible(s, q, cache, reader='same', generation=1, visible=cold, limit=1)
    require(tiny['over'] and not tiny['text'] and not tiny['retained'] and
            tiny['held'] == tiny['unresolved'] and not tiny['can_authorize'], 'truncated update')
    out['over'] = dict(rc12=tiny['mode'], needed=tiny['needed'], sent=tiny['tokens'])
    return out


def measure(t):
    n, s, pages = source(t)
    snap = n.g.snapshot()
    version = fp(pages)
    required = _required(n, s, pages)
    baseline = read(P10/'joint_result.json')[str(t)]
    archived = read(P11/'layout_result.json')[str(t)]
    frozen = read(P11/'layouts.lock.json')['evidence'][str(t)]
    require(sorted(required) == archived['required'] and len(required) == baseline['full_hold'],
            'missing full review')
    modes = {}
    for name in ('original', 'directory', 'first', 'shared'):
        view = s if name == 'directory' else n.prepare(s.z, 3, mode=name)
        require(view.identity == frozen[name]['sha'] and view.rebuild() == s.plan['tasks'][0],
                'placement changed')
        result = evaluate(n, view, pages, required)
        require(all(v == archived['modes'][name][k] for k, v in result.items()), 'rc11 replay')
        modes[name] = result
    old = modes['original']
    current = modes['directory']
    rc10 = old['prepared'] + old['cold_old']
    require(rc10 == baseline['totals']['independent_review'] and old['held'] == current['held']
            and old['extra'] == baseline['extra_wait'], 'rc10 replay')
    repeated = compare(s, t)['summary']['old']
    require(repeated == baseline['old'], 'changed denominator')
    cold = n.review_read(s, pages)
    r = Review(n, s, pages)
    _physical(cold, r)
    require(cold['needed'] == current['cold'] and cold['held'] == current['held']
            and cold['view'] == baseline['view'] and set(cold['obligations']) == r.held,
            'different cold read')
    again = _repeat(n, s, pages, cold, r)
    changes = _changes(n, s, pages, cold, r)
    fallback = _counterexamples(n, s, pages, cold)
    require(snap == n.g.snapshot() and version == fp(pages), 'modified inputs')
    return dict(required=sorted(required), proposal_hash=version, page_sizes=list(map(len, pages)),
                repeated_body=repeated, rc10=rc10, rc11_default=modes['first']['total'],
                rc12_default=current['total'], delta_vs_rc10=current['total'] - rc10,
                delta_vs_rc11=current['total'] - modes['first']['total'],
                pass_material=current['total'] < rc10 and len(current['extra']) <= len(baseline['extra_wait']),
                controls=modes, reread=again, changes=changes, fallback=fallback)


def report():
    return {str(t): measure(t) for t in (2, 6)}


def cpu():
    """Non-deterministic separate timing. Fresh network each trial. Exclude fixtures."""
    out = {}
    variants = [('rc10', Network10, {}), ('rc11', Network11, {}),
                ('rc11_directory', Network11, dict(mode='directory')), ('rc12', Offline12, {})]
    for t in (2, 6):
        base, z = fixture(t)
        pages = answers(t)
        timings = {name: [] for name, _, _ in variants}
        for i in range(9):
            for name, cls, kwargs in variants[i % 4:] + variants[:i % 4]:
                n = cls(base.g, base.d)
                start = process_time_ns()
                s = n.prepare(z, 3, **kwargs)
                prepared = process_time_ns()
                cold = n.review_read(s, pages)
                read_end = process_time_ns()
                require(not cold['over'] and not cold['unresolved'], 'CPU read')
                row = dict(prepare=prepared-start, read=read_end-prepared, total=read_end-start)
                if name == 'rc12':
                    key = cold['held'][0]
                    q = edited(pages, [key])
                    a = process_time_ns()
                    cache = n.retain(s, pages, cold, reader='cpu', generation=1)
                    b = process_time_ns()
                    n.reread(s, q, [key])
                    c = process_time_ns()
                    delta = n.update_visible(s, q, cache, reader='cpu', generation=1, visible=cold)
                    d = process_time_ns()
                    require(delta['mode'] == 'patch', 'CPU patch')
                    row.update(retain=b-a, reread=c-b, patch=d-c)
                if i:
                    timings[name].append(row)
        out[str(t)] = {name: {k: round(median(x[k] for x in rows)/1e6, 3) for k in rows[0]}
                       for name, rows in timings.items()}
    return out


if __name__ == '__main__':
    result = report()
    write(HERE/'layout_result.json', result)
    print({t: r['rc12_default'] for t, r in result.items()})
