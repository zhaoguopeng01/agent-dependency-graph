"""Offline scoring of complete ranked suggestions. No generation or new run reads.

budgets() is independent of the references. report(pred) is for sealed predictions
only. All exported positions are 1-based within an event, including both branches.
An event destination hit says nothing about finding its source or approving a use.
"""
from collections import Counter
from copy import deepcopy

from local14 import HERE14, pin, read, require
from graph10 import ClauseEvidenceIndex, alignment, bound_receipt, split

SIZES = {'9': 6, '13': 28, 'wrong2': 10, 'wrong3': 10}
ARMS = ('direct', 'action')


def _sealed(version, name):
    root = HERE14.parent / f'G4_rc{version}_v1'
    hashes = [line.split('  ', 1) for line in (root / 'SHA256SUMS').read_text().splitlines()]
    require([h for h, path in hashes if path == name] == [pin(root / name)], 'archive drift ' + name)
    return read(root / name)


def _without_note(item):
    d = deepcopy(item)
    v = d['input']
    v['本期新增'] = [s for s in v['本期新增'] if s != 'H']
    v['截至当前的原件'] = [s for s in v['截至当前的原件'] if s['id'] != 'H']
    require('H' not in d['refs'], 'note survived in draft references')
    return d


def _old():
    """Replay the rc11 j=1 candidate graph once per draft, with both input views."""
    graph = ClauseEvidenceIndex()
    lock = _sealed(11, 'old.lock.json')
    numbers, drafts, versions = {}, {}, {}
    original, masked = set(), set()
    cost = 0
    for ev, size in SIZES.items():
        row = _sealed(4, f'runs/{ev}/G.json')
        item = {k: row[k] for k in ('input', 'conditions', 't', 'refs')}
        doc = 'wrong2' if ev == 'wrong3' else ev
        parts = split(item['input']['上一份工作稿'], item['t'] - 1)
        require(len(parts) == size and [(k, t) for k, t, _ in parts] ==
                [(r['key'], r['fragment']) for r in item['conditions']], 'segment drift')
        numbers[ev] = {k: i for i, (k, _, _) in enumerate(parts, 1)}
        if doc not in drafts:
            rec = _sealed(11, f'runs/old/{doc}/1/checked.json')
            u = rec['usage']
            require((rec['doc'], rec['round'], rec['method']) == (doc, 1, 'old') and
                    not rec['invalid'] and rec['edges'] and u['request_sha256'] == lock['req'][doc]
                    and u['stop'] == 'stop' and u['events'] == 1, 'old receipt')
            cost += u['input'] + u['output']
            drafts[doc] = parts
            rows = [(k, t, b) for k, t, b, _ in alignment(parts)]
            semantic = bound_receipt(rows, rec['edges'])
            versions[doc] = graph.update(doc, parts, semantic, extractor='score11')['version']
        require(parts == drafts[doc], 'parallel branches must share a draft')
        for current, target in [(_without_note(item), masked), (item, original)]:
            for a in graph.event_review(doc, versions[doc], current)['alerts']:
                require(a['can_authorize'] is False, 'alert is advisory')
                target.add((ev, a['src'], a['dst']))
    return numbers, original, masked, cost


def _destinations(numbers, alerts):
    return {ev: sorted({numbers[ev][dst] for e, _, dst in alerts if e == ev}) for ev in SIZES}


def budgets():
    """Return only the number of unique original alert destinations per event."""
    numbers, original, _, _ = _old()
    return {ev: len(seq) for ev, seq in _destinations(numbers, original).items()}


def _validate(pred):
    require(type(pred) is dict and set(pred) == set(ARMS), 'expected direct and action')
    for events in pred.values():
        require(type(events) is dict and events.keys() == SIZES.keys(), 'event keys')
        for ev, seq in events.items():
            require(type(seq) is list and all(type(i) is int and 1 <= i <= SIZES[ev] for i in seq)
                    and len(seq) == len(set(seq)), 'invalid or repeated position ' + ev)


def _references(numbers):
    universe = {(e, i) for e, n in SIZES.items() for i in range(1, n + 1)}
    labels = {}
    for version, name in [(5, 'positions'), (7, 'sensitivity')]:
        rows = [r for r in _sealed(version, name + '/labels.json') if str(r['k']) in SIZES]
        ref = {(str(r['k']), numbers[str(r['k'])][r['key']]): r['label'] for r in rows}
        require(len(rows) == len(ref) and ref.keys() == universe and
                set(ref.values()) <= {'应复查', '不确定', '脱离本期', '稳定可沿用'}, 'position reference')
        labels['rc' + str(version)] = ref
    gaps = _sealed(12, 'reverse_result.json')['stable_targets']['first_absent']
    missed = {(e, numbers[e][b]) for e, _, b in gaps}
    require(len(missed) == len(gaps) == 3, 'legacy destination drift')
    pairs = _sealed(6, 'pair_check/blind.json')
    endpoints = {(e, r['id']): numbers[e][r['dst']] for e in SIZES
                 for r in pairs['wrong2' if e == 'wrong3' else e]['candidates']}
    judgments = _sealed(7, 'edge_review/labels.json')
    require(len(endpoints) == len(judgments) == 127 and
            endpoints.keys() == {(str(x['k']), x['id']) for x in judgments}, 'event reference')
    # A single selected destination can cover multiple historically rated events.
    impacts = Counter((str(x['k']), endpoints[str(x['k']), x['id']])
                      for x in judgments if x['label'] == '影响')
    require(sum(impacts.values()) == 40, 'impact reference drift')
    return labels, missed, impacts


def _score(chosen, ref):
    must = {p for p, label in ref.items() if label == '应复查'}
    caution = {p for p, label in ref.items() if label == '不确定'}
    return dict(must=len(must), hit=len(chosen & must), miss=len(must - chosen),
                caution=len(caution), missing_unknown=len(caution - chosen),
                extra=len(chosen - must - caution))


def _capacity(ref, caps):
    """Hindsight bound, never a selection rule. Protect uncertain items separately."""
    counts = Counter((e, label) for (e, _), label in ref.items())
    rows = {}
    for e, cap in caps.items():
        must = counts[e, '应复查']
        protected = must + counts[e, '不确定']
        rows[e] = dict(must=must, max_hit=min(must, cap), min_miss=max(0, must - cap),
                       min_miss_including_unknown=max(0, protected - cap))
    return dict(by_event=rows, **{k: sum(row[k] for row in rows.values())
                                  for k in next(iter(rows.values()))})


def _measure(seq, labels, missed, impacts):
    chosen = {(e, i) for e, indices in seq.items() for i in indices}
    def summary(events):
        keep = {p for p in chosen if p[0] in events}
        scores = {name: _score(keep, {p: v for p, v in ref.items() if p[0] in events})
                  for name, ref in labels.items()}
        return dict(selected=len(keep), **scores, legacy_dst_hit=len(keep & missed),
                    impact_dst_hit=len(keep & impacts.keys()), impact_event_hit=sum(impacts[p] for p in keep))
    return dict(**summary(SIZES), by_event={e: summary([e]) for e in SIZES}, positions=seq)


def report(pred):
    """pred[direct|action][event] is a ranked list with no mandatory quota fill."""
    _validate(pred)
    numbers, original, masked, cost = _old()
    before = _destinations(numbers, original)
    old = _destinations(numbers, masked)
    caps = {e: len(seq) for e, seq in before.items()}
    require(old == before, 'old destinations changed after excluding H, revisit budget')
    full = {'old': old, **deepcopy(pred)}
    limited = {a: {e: seq[:caps[e]] for e, seq in ranks.items()} for a, ranks in full.items()}
    labels, missed, impacts = _references(numbers)
    capacity = {name: _capacity(ref, caps) for name, ref in labels.items()}
    grades = {a: _measure(seq, labels, missed, impacts) for a, seq in limited.items()}
    for grade in grades.values():
        for name, cap in capacity.items():
            grade[name]['avoidable_miss'] = grade[name]['miss'] - cap['min_miss']
            for e, row in cap['by_event'].items():
                score = grade['by_event'][e][name]
                score['avoidable_miss'] = score['miss'] - row['min_miss']
    return dict(budgets=caps, old=dict(round=1, reused_tokens=cost, original_alerts=len(original),
                masked_alerts=len(masked), original_positions=before, added=len(masked - original),
                removed=len(original - masked)), reference=dict(
                    capacity=capacity,
                    positions=[dict(event=e, number=i, key=k, rc5=labels['rc5'][e, i],
                                    rc7=labels['rc7'][e, i], legacy_dst=(e, i) in missed,
                                    impact_events=impacts[e, i])
                               for e in SIZES for k, i in numbers[e].items()],
                    legacy_destinations=len(missed), impact_destinations=len(impacts),
                    impact_events=sum(impacts.values())),
                budgeted=grades,
                full={a: _measure(seq, labels, missed, impacts) for a, seq in full.items()})
