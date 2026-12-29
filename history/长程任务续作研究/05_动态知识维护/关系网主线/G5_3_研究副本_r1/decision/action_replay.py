"""Read-only Pydantic 10-release replay. Emit to stdout or verify the frozen record."""
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'G5_独立局部验证_v1'
if not __debug__ or not sys.flags.isolated or not sys.dont_write_bytecode:
    raise SystemExit("run with -I -B, without -O")


def guard(event, args):
    writing = event == 'open' and args[2] & (
        os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    if writing or event.startswith(('socket.', 'subprocess.', 'os.system', 'os.mkdir',
                                    'os.rename', 'os.remove', 'os.rmdir', 'os.truncate')):
        raise RuntimeError(f'blocked side effect: {event}')


sys.addaudithook(guard)
sys.path.insert(0, str(OLD))
from replay5 import METHODS, encode, replay
from cases5 import packages, package_jobs


def sha(data):
    return hashlib.sha256(data).hexdigest()


def match(manifest, paths):
    rows = dict(reversed(line.split('  ', 1)) for line in (OLD / manifest).read_text().splitlines())
    for p in paths:
        assert sha(p.read_bytes()) == rows[os.path.relpath(p, OLD)], p


def consume(previous, pairs):
    """Build and execute the change list for the next direct-dependency manifest in memory."""
    plan = dict(pairs)
    assert len(plan) == len(pairs)
    actual = previous.copy()
    edits = {}
    for name in sorted(previous.keys() | plan.keys()):
        if previous.get(name) != plan.get(name):
            edits[name] = plan.get(name)
            if name not in plan:
                del actual[name]
            else:
                actual[name] = plan[name]
    assert actual == plan
    return actual, edits


def downstream(values):
    state = {}
    for v in values:
        state, edits = consume(state, v['install'])
        yield dict(after=state, edits=edits)


def recompute_install(v):
    # Recheck only the consumer's one requested calculation, leaving other fields untouched.
    install = package_jobs('P3', False)[0]['install']
    return dict(v, install=install(v.__getitem__))


def main():
    archives = packages('P3')
    match('sources.sha256', [archives[0].parents[1] / 'selection.json', *archives])
    match('SHA256SUMS', [OLD / name for name in ('cases5.py', 'replay5.py', 'gold_pkg.py')])
    traces = {k: replay('P3', k, restart=True) for k in METHODS}
    # Each method independently inherits its own previous results. No PKG-INFO as input.
    values = {m: [r['values'] for r in tr] for m, tr in traces.items()}
    repair = 'direct_plus_install'
    values[repair] = [values['direct'][0]] + [recompute_install(v) for v in values['direct'][1:]]
    predictions = {m: list(downstream(vs)) for m, vs in values.items()}

    # Open recorded outputs and published metadata only after planning.
    match('SHA256SUMS', [OLD / 'P3.json'])
    frozen = json.loads((OLD / 'P3.json').read_bytes())['methods']
    from gold_pkg import gold
    truth = [gold(p) for p in archives]
    target = list(downstream(truth))
    assert len(archives) == 10 and all(len(g) == 10 for g in truth)
    for m, tr in traces.items():
        for i, (r, rec) in enumerate(zip(tr, frozen[m]['timeline'], strict=True)):
            assert r['label'] == archives[i].name == rec['label']
            assert r['ran'] == rec['ran'] and r['changed'] == rec['changed']
            assert {n: sha(encode(r['values'][n]).encode()) for n in r['ends']} == rec['values']
            if m == 'G5':
                assert r['refs'] == rec['edges'] == traces['journal'][i]['refs']
                assert r['refs'] == traces['content'][i]['refs'] == traces['direct'][i]['refs']
                assert r['ran'] == traces['journal'][i]['ran'] == traces['content'][i]['ran']
    summary = {}
    for m, vs in values.items():
        out = predictions[m]
        assert out[0] == target[0]
        tr = traces.get(m, traces['direct'])
        counts = dict(recomputations=sum(len(r['ran']) for r in tr[1:]) + (9 if m == repair else 0),
                      install_recomputations=sum('install' in r['ran'] for r in tr[1:]) +
                                             (9 if m == repair else 0),
                      edits_match_only=0, resulting_manifest_ok=0, changed_manifest_ok=0,
                      stable_manifest_ok=0, first_wrong=0, still_wrong=0, side_edits=0,
                      all_ten_fields_ok=0, unchanged_fields_wrong=0, required_fields_wrong=0)
        for i in range(1, len(vs)):
            ok = out[i]['after'] == target[i]['after']
            prior_ok = out[i-1]['after'] == target[i-1]['after']
            counts['edits_match_only'] += out[i]['edits'] == target[i]['edits']
            counts['resulting_manifest_ok'] += ok
            counts['changed_manifest_ok' if target[i]['edits'] else 'stable_manifest_ok'] += ok
            counts['first_wrong'] += not ok and prior_ok
            counts['still_wrong'] += not ok and not prior_ok
            counts['side_edits'] += len(out[i]['edits'].keys() - target[i]['edits'].keys())
            bad = [n for n, v in truth[i].items() if vs[i][n] != v]
            if m == repair:
                assert bad == ['body']
            counts['all_ten_fields_ok'] += not bad
            for n in bad:
                key = ('unchanged_fields_wrong' if truth[i][n] == truth[i-1][n]
                       else 'required_fields_wrong')
                counts[key] += 1
        summary[m] = counts

    # Paired post-hoc intervention. Same previously correct state, replace only the
    # intermediate dependency table with its preceding value, then compute install.
    rows = []
    for i in range(1, len(archives)):
        before, now = values['G5'][i-1:i+1]
        stale = recompute_install(dict(now, requires=before['requires']))
        prior_state = predictions['G5'][i-1]['after']
        after, edits = consume(prior_state, stale['install'])
        assert recompute_install(now)['install'] == now['install']
        rows.append(dict(release=truth[i]['version'], required=target[i],
                         actual={m: out[i] for m, out in predictions.items()},
                         previous_requires_only=dict(after=after, edits=edits,
                                                     correct=after == target[i]['after'])))
    assert sum(bool(x['required']['edits']) for x in rows) == 7
    assert all(x['previous_requires_only']['correct'] == (not x['required']['edits']) for x in rows)
    assert all(summary[m]['resulting_manifest_ok'] == 9 for m in ('G5','journal','content','full',repair))
    assert summary['direct']['resulting_manifest_ok'] == 0
    assert summary[repair]['all_ten_fields_ok'] == 0
    assert all({*x['required']['edits']} <= {'pydantic-core'} for x in rows)
    return dict(study='P3, legacy G5, post-hoc downstream manifest, no installation',
                trace_sha256=sha((OLD / 'P3.json').read_bytes()), initial=target[0]['after'],
                updates=len(rows), summary=summary, chronology=rows)


if __name__ == '__main__':
    result = main()
    if sys.argv[1:] == ['--check']:
        assert result == json.loads((HERE / 'action_results.json').read_bytes())
        print('PASS: 10 releases, 5 legacy methods, 1 local recheck, 9 paired interventions')
    elif len(sys.argv) == 1:
        print(json.dumps(result, sort_keys=True, indent=2))
    else:
        raise SystemExit('usage: action_replay.py [--check]')
