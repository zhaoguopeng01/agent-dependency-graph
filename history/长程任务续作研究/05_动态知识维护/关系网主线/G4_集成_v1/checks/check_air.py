"""Offline acceptance for Airflow. Generation never receives a future event or the gold files."""
import contextlib
import csv
import io
import json
import random
import runpy
import statistics
import sys
import tempfile
import time
from collections import Counter
from hashlib import sha256
from itertools import islice
from pathlib import Path

from adapt_air import Airflow, F, HERE, METHODS, blank, checked, intake, rows, stable

OUT = HERE / 'output'
REF = F / 'audit/ref'
BATCH = (3, 19, 46, 89, 96)  # first open/result/announce, then original chronological batches


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode()


def keep(name, data):
    path = OUT / ('air_' + name)
    if path.exists():
        assert path.read_bytes() == data, path
    else:
        with path.open('xb') as out:
            out.write(data)


def issue(controller, event):
    changes = controller.step(event)
    return dict(id=event['id'], round=event['round'], patch=changes,
                tables={f: values.copy() for f, values in controller.state.items()})


def prediction(end):
    # Materialise each method's own history before opening any evaluation file.
    visible = {}

    def read():
        for x in rows():
            visible[x['id']] = x
            yield x

    compiled = []
    methods = {m: cls() for m, cls in METHODS.items()}
    for event in islice(intake(read()), end):
        sid = event['id']
        assert next(reversed(visible)) == sid
        answers = {m: issue(model, event) for m, model in methods.items()}
        compiled.append((event, answers, methods['G4-AB'].changes))
    return compiled, methods, visible


def reference():
    # These two original scripts only write with --build. No runner imports.
    proof = {}
    for script in ['reference.py', 'expected.py']:
        path = REF / script
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            argv = sys.argv
            try:
                sys.argv = [str(path)]
                runpy.run_path(str(path), run_name='__main__')
            finally:
                sys.argv = argv
        proof[script] = buf.getvalue().strip()
    return proof


def position(patch):
    return {(table, name): v for table, cols in patch.items() for name, v in cols.items()}


def deliver(rows_out, event, answer, changes, source):
    rows_out.append(encode(dict(**answer, key_history=changes, utc=event['utc'],
                                source=source, kind=event['type'], warnings=event['warnings'])))


def evaluate(compiled, methods, visible, end):
    evidence = reference() if end == 96 else {}
    ref = json.loads((REF / 'expect.json').read_bytes())[:end]
    corpus = json.loads((REF / 'gold.json').read_bytes())
    rounds = {r['start']: r for r in corpus['rounds']}
    counts = Counter(prefixes=0, steps=0, change=0, retain=0, source_only=0,
                     miss=0, wrong=0, harm=0, extra=0)
    state, refs = blank(), blank()
    retained, rows_out, steps, post, arrived, witnessed = [], [], [], [], {}, set()
    for (event, answers, changes), expected in zip(compiled, ref, strict=True):
        sid, r = event['id'], event['round']
        assert sid == expected['id'] and r == expected['round']
        assert event['utc'] == visible[sid]['ts']
        assert event['candidates'] == rounds[r]['candidates']
        if event['type'] in ('announce', 'fix'):
            field = 'announced' if event['type'] == 'announce' else 'corrected'
            assert event['public'] == rounds[r][field]
        if event['type'] == 'fix':
            assert event['amends'] == rounds[r]['announcement']
        source = {k: visible[sid][k] for k in ('file', 'line', 'subject', 'body_sha')}
        if sid in corpus['locator']:
            assert source == corpus['locator'][sid]
        arrived[sid] = event
        prior = {f: t.copy() for f, t in state.items()}
        truth = position(expected['patch'])
        for (f, k), val in truth.items():
            if val is None:
                del state[f][k]
            else:
                state[f][k] = val
        for name, answer in answers.items():
            got = position(answer['patch'])
            misses = truth.keys() - got.keys()
            wrong = {key for key in truth.keys() & got.keys() if truth[key] != got[key]}
            extras = got.keys() - truth.keys()
            harm = {key for key in extras if prior[key[0]].get(key[1]) != got[key]}
            if misses or wrong or extras or state != answer['tables']:
                failure = dict(method=name, event=event, got=answer,
                               expected=expected, expected_tables=state,
                               missing=sorted(misses), wrong=sorted(wrong),
                               harm=sorted(harm), extra=sorted(extras))
                payload = encode(failure)
                keep('failure_' + sha256(payload).hexdigest()[:12] + '.json', payload)
                raise AssertionError((sid, name, len(misses), len(wrong), len(harm)))
        # Independent change ledger, not the handoff's own selection of rows.
        edited = set()
        for c in changes:
            k, f = c['key']
            after = c['after']
            pkg = k.split('/')[-1]
            sources = after['sources']
            assert sid in sources and len(set(sources)) == len(sources)
            assert after['event'] == sid and after['time'] == event['utc']
            if event['type'] == 'fix':
                assert event['amends'] in sources
            assert all(a in arrived and pkg in arrived[a]['candidates'] for a in sources)
            assert all(a in corpus['locator'] for a in sources)
            witnessed.update(sources)
            if f not in state:
                assert f == 'withdrawal' and event['type'] == 'yank'
                continue
            if f == 'board':
                assert k.split('/')[0] in sources
            if 'value' not in c['changes']:
                assert after['value'] == prior[f].get(k) and 'sources' in c['changes']
                counts['source_only'] += 1
                continue
            before = c['before']
            assert prior[f].get(k) == (before['value'] if before else None)
            assert after['value'] == truth[f, k]
            if f == 'live' and after['value']:
                assert all(i in sources for i in [r, rounds[r]['decision']])
            if f == 'todo' and after['value'] is None:
                assert refs[f][k] in sources and r in sources
            edited.add((f, k))
            refs[f][k] = sid
            counts[f] += 1
        assert edited == set(truth)
        deliver(rows_out, event, answers['G4-AB'], changes, source)
        counts['prefixes'] += 1
        count = len({k.split('/')[-1] for f, k in truth})
        keep_count = len(event['candidates']) - count
        if event['type'] != 'open':
            counts.update(steps=1, change=count, retain=keep_count, mixed=int(bool(keep_count and count)))
        if not truth:
            retained.append(sid)
        if event['type'] == 'result':
            # Later announcements are evaluation-only, never applied to earlier G4 state.
            board = answers['G4-AB']['tables']['board']
            prop = {k:stable(v) for k, v in event['candidates'].items() if board[r+'/'+k]=='READY'}
            hold = [k for k in event['candidates'] if board[r+'/'+k] == 'CHECK']
            later = rounds[r]['confirmed']
            assert all(later.get(k) == v for k, v in prop.items())
            assert later.keys() == prop.keys() | set(hold)
            post.append(dict(id=sid, complete=prop == later, hold=hold, ready=len(prop)))
        steps.append(dict(id=sid, round=r, kind=event['type'], changed=count, kept=keep_count,
                          writes=len(truth), all_correct=len(answers)))
        if sid == 'F23976':
            assert state['todo']['fab']=='F23910/CHECK' and state['live']['fab']=='F23700/2.1.0'
        if sid == 'F23982':
            assert state['live']['fab']=='F23910/2.2.0' and 'fab' not in state['todo']
        if sid == 'F24479':
            assert state['todo'] == {'edge3':'F24295/OUT'}
        if sid == 'F24661':
            assert 'edge3' not in state['todo']
    result = dict(counts=dict(counts), operations={k:dict(m.ops) for k,m in methods.items()},
                  unchanged=retained, witness_count=len(witnessed), post=post, reference=evidence)
    if end == 96:
        assert [counts[k] for k in ['prefixes','steps','change','retain','board','live','todo']] == [
            96, 69, 1343, 730, 2069, 664, 33]
        assert len(post) == 25 and sum(e['complete'] for e in post) == 24
        assert state['todo']=={'redis':'F24752/OUT'} and state['live']['redis']=='F24627/4.2.0'
        assert sum(x=='DRAFT' for k,x in state['board'].items() if k.startswith('F23349/')) == 48
        assert state['board']['F23349/git']=='OUT'
        assert [{k:v for k,v in e.items() if k!='amends'} for e, _, _ in compiled] == list(checked(visible.values()))
        keep('history.jsonl', b''.join(rows_out))
        keep('counts.json', encode(steps))
        for f, content in methods['G4-AB'].state.items():
            buf = io.StringIO()
            out = csv.writer(buf, lineterminator='\n')
            out.writerow(['key', 'value', 'candidate', 'change_source'])
            for k, v in sorted(content.items()):
                candidate = ''
                if f == 'board':
                    r, package = k.split('/')
                    candidate = arrived[r]['candidates'][package]
                out.writerow([k,v,candidate,refs[f][k]])
            keep(f+'.csv', buf.getvalue().encode())
    return result


def probes():
    old = json.loads((F / 'audit/adverse/synthetic.json').read_bytes())
    results = {}
    for name, sample in old.items():
        a = Airflow()
        seq = list(intake(sample['mail']))
        for event in seq:
            patch = a.step(event)
        assert a.state == sample['expected'], (name, a.state)
        assert not any(patch.values())
        results[name] = dict(warnings=seq[-1]['warnings'], final=a.state,
                             final_patch=patch, metadata=a.changes)
    assert 'review conditional scope' in results['if_only']['warnings']
    assert results['reaffirm_out']['metadata'][0]['changes'] == ['sources']
    # The first A exclusion is delayed until after B has already shipped.
    # Its *effective time*, unlike its receipt, is independently supplied.
    sample = old['reaffirm_out']
    seq = list(intake(sample['mail']))
    late = [seq[0], *seq[2:5], dict(seq[1], utc=seq[5]['utc'], effective=seq[1]['utc'])]
    assert [e['utc'] for e in late] == sorted(e['utc'] for e in late)
    a = Airflow()
    for e in late:
        patch = a.step(e)
    assert a.state == sample['expected']
    assert a.net.at(('A/amazon','board'),4)['value'] == 'DRAFT'
    assert patch['board'] == {'A/amazon':'OUT'} and not patch['todo']
    results['first_late_explicit_date'] = dict(final=a.state, final_patch=patch,
        effective=late[-1]['effective'], received=late[-1]['utc'])
    return results


def benchmark(n=7):
    """Same materialised outputs for all methods. Include data load and writes."""
    rng = random.Random(8)
    costs = {k:[] for k in METHODS}
    cpu, wall = time.process_time_ns, time.perf_counter_ns
    operations = {}
    for i in range(n+1):
        order = list(METHODS)
        rng.shuffle(order)
        check = set()
        for m in order:
            with tempfile.TemporaryDirectory(dir=OUT, prefix='air_bench_') as temp:
                start, t = cpu(), wall()
                raw = list(rows())
                lookup = {x['id']:x for x in raw}
                events = list(intake(raw))
                load = cpu() - start
                update = size = 0
                hashes = sha256()
                z = METHODS[m]()
                for e in events:
                    t0 = cpu()
                    record = issue(z, e)
                    update += cpu()-t0
                    src = lookup[e['id']]
                    record['source'] = [src['file'], src['line'], src['body_sha']]
                    payload = encode(record)
                    size += len(payload)
                    (Path(temp)/(e['id']+'.json')).write_bytes(payload)
                    hashes.update(payload)
                cpu_end, wall_end = cpu()-start, wall()-t
                check.add(hashes.hexdigest())
                if i:
                    costs[m].append(dict(cpu=cpu_end/1e6, wall=wall_end/1e6, read_parse=load/1e6,
                                         update=update/1e6, export=(cpu_end-load-update)/1e6))
                if i == n:
                    extra = z.net.trace if m == 'G4-AB' else z.data()
                    operations[m] = dict(snapshots_bytes=size, sha256=hashes.hexdigest(),
                                         replay_data_bytes=len(encode(extra)), calls=dict(z.ops))
            del z
        assert len(check)==1
    medians = {m:{name:round(statistics.median(r[name] for r in samples),3)
                   for name in samples[0]} for m,samples in costs.items()}
    return dict(n=n, unit='ms', medians=medians, sizes=operations, samples=costs)


def run(end=96):
    if not __debug__:
        raise RuntimeError('requires enabled checks')
    assert end in BATCH
    compiled, methods, visible = prediction(end)
    result = evaluate(compiled, methods, visible, end)
    if end == 96:
        result['controlled'] = probes()
    keep('batch_'+str(end)+'.json', encode(result))
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['bench']:
        result = benchmark()
        keep('cost.json', encode(result))
        print(result['medians'],result['sizes'])
    else:
        print(run(int(sys.argv[1]) if sys.argv[1:] else 96)['counts'])

