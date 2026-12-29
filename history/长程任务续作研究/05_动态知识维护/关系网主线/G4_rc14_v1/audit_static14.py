"""Offline static-direction scoring. The unit is (draft, source, user).

The first reference identifies the three old gaps. Rejudgments, including
disagreement, determine the rows of the confusion matrices. No event labels,
delivery outcomes or new inference enter these scores.
"""
import json
from collections import Counter

import trials14 as trials
from audit_targets14 import _sealed
from local14 import HERE14, P13, pin, read, require

LABELS = ('明确', '不成立', '模糊', '分歧', '未判')
VERDICTS = ('明确', '待核', '排除')


def _receipts():
    lock = read(HERE14 / 'trials.lock.json')
    require(lock['parent'] == pin(P13 / 'SHA256SUMS') and
            all(pin(HERE14 / f) == h for f, h in lock['fixed'].items()), 'static lock drift')
    client = lock['client']
    jobs = [('static', k, arm) for k in trials.DOC for arm in trials.ARMS]
    expected = {trials.root(*job) / 'try1/answer.json' for job in jobs}
    require(set((HERE14 / 'runs/static').rglob('answer.json')) == expected,
            'missing or extra static receipt')
    seen, outputs = set(), {}
    costs = {arm: Counter() for arm in trials.ARMS}
    for job in jobs:
        _, k, arm = job
        record = trials.one(job)  # default replay validates request, usage, schema and checked.json
        u = record['usage']
        raw = read(trials.root(*job) / 'try1/answer.json')['raw']
        a = raw['audit']
        require(raw['model'] == client['name'] and a['effort'] == client['effort'] and
                a['binary_sha256'] == client['client'] and a['authentication'] == 'chatgpt' and
                a['per_call_ephemeral'] and a['isolated_dynamic_tools'] and
                not any(a[v] for v in ('inherited_sources', 'tools_requested', 'base_instructions',
                                       'developer_instructions')), 'static identity or isolation')
        require(u['thread'] not in seen and u['thread'], 'duplicate static thread')
        seen.add(u['thread'])
        costs[arm].update({f: u[f] for f in ('input', 'output', 'reason', 'cached')})
        costs[arm].update(calls=1, total=u['input'] + u['output'])
        outputs[k, arm] = record['output']
    costs['combined'] = costs['direct'].copy()
    costs['combined'].update(costs['action'])
    return outputs, {arm: dict(c) for arm, c in costs.items()}


def _directions(outputs, probe):
    added = {tuple(x['pair']): x for x in probe['additional']}
    require(len(added) == len(probe['additional']) == 27 and
            Counter(x['label'] for x in added.values()) == probe['checks'] ==
            {'明确': 7, '不成立': 14, '模糊': 2, '分歧': 4}, 'rc13 additional drift')
    checks = _sealed(6, 'pair_check/result.json')['pairs']
    checked = {(str(r['k']), r['src'], r['dst']): r['judged'] for r in checks}
    require(len(checked) == len(checks) == 105, 'rc6 rejudgment drift')
    missing = _sealed(12, 'reverse_result.json')['stable_targets']['first_absent']
    require(missing == probe['before']['missing_all'] == probe['stable_missing_recovered']
            and len(missing) == 3 and {tuple(p) for p in missing} ==
            {p for p, r in added.items() if r['reference']}, 'legacy gaps drift')

    rows = {}
    for k in trials.DOC:
        parts = trials.source(k)
        extras, ids = trials.pool(k)
        require(len(ids) == len(extras) + 4 and all(outputs[k, a].keys() == ids.keys()
                for a in trials.ARMS), 'different static pool')
        for mark, (i, j) in ids.items():
            require(i != j and 1 <= min(i, j) <= max(i, j) <= len(parts), 'invalid direction')
            pair = k, parts[i - 1][0], parts[j - 1][0]
            require(pair not in rows and ((i, j) in extras) == (pair in added),
                    'duplicate or mismatched directed triple')
            if pair in added:
                label, origin = added[pair]['label'], added[pair]['origin']
            else:
                label = checked.get(pair, '未判')
                origin = 'rc6_pair_check' if pair in checked else 'unjudged'
            rows[pair] = dict(pair=list(pair), positions=[i, j], id=mark, label=label, origin=origin,
                              **{a: outputs[k, a][mark]['verdict'] for a in trials.ARMS})
    require(len(rows) == 39 and added.keys() <= rows.keys(), 'missing static directions')
    return ([rows[p] for p in sorted(added)], [rows[p] for p in sorted(rows.keys() - added.keys())],
            [rows[tuple(p)] for p in missing])


def _score(rows, arm):
    matrix = {label: dict.fromkeys(VERDICTS, 0) for label in LABELS}
    for row in rows:
        require(row['label'] in LABELS and row[arm] in VERDICTS, 'unknown static label')
        matrix[row['label']][row[arm]] += 1
    clear = matrix['明确']
    return dict(confusion=matrix, clear_retained=clear['明确'], clear_deferred=clear['待核'],
                clear_excluded=clear['排除'], clear_not_confirmed=clear['待核'] + clear['排除'],
                false_confirmed=matrix['不成立']['明确'])


def _summary(rows):
    return dict(n=len(rows), labels=dict(Counter(r['label'] for r in rows)),
                **{a: _score(rows, a) for a in trials.ARMS}, rows=rows)


def report():
    outputs, cost = _receipts()
    probe = _sealed(13, 'probe_result.json')
    additional, controls, missing = _directions(outputs, probe)
    return dict(additional=_summary(additional), controls=_summary(controls),
                legacy_missing=missing, cost=cost,
                reused_tokens=dict(rc11_extraction=probe['reused'], rc13_probe=probe['cost']['total']))


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))
