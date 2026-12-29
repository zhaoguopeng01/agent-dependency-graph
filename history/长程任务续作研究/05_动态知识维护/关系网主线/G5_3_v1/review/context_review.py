"""Local G5.3 context audit. Run with Python 3.12 -I -B, no client or network."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from collections import Counter
from threading import Barrier
import json
import sys
import stat

if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode
        and sys.version_info[:2] == (3, 12)):
    raise RuntimeError('use Python 3.12 -I -B')


def offline(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.system')):
        raise RuntimeError('no network or subprocess in context review')


sys.addaudithook(offline)
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from harness53 import session, old, put, js, Policy, HIST
from context53 import MAX_LINKS, MAX_RETURN

TOTAL = Counter()


def reconstruct(s, packet):
    """Only consume receipts serialized in the request plus this new result.
    The trace supplies candidate positions, never a prior text or version map.
    Compare the reconstructed files against the independent public publisher.
    """
    assert not packet.get('partial') and packet['can_authorize'] is False
    assert stat.S_IMODE(s.b.top.stat().st_mode) == 0o700
    assert s.b.top.parent == Path('/private/tmp') and not s.b.top.is_symlink()
    view = s.r['v4r3']['views'][-1]
    assert len(js(packet).encode()) == view['bytes'] <= MAX_RETURN
    assert view['base'] == packet['base'] and view['at'] == packet['revision']
    assert bool(view['anchors']) == (packet['base'] is not None)
    rows = s.requests[-1][0]['input']
    outputs = {x['call_id']: (i, x['output']) for i, x in enumerate(rows)
               if x.get('type') == 'function_call_output'}
    stream = []
    cursor = -1
    for pos in view['anchors']:
        event = s.r['dynamic'][pos]
        i, text = outputs[event['id']]
        assert cursor < i and event['ok'] is True and text == js(event['result'])
        cursor = i
        stream.append(json.loads(text))
    files, previous = {}, None
    for reply in [*stream, packet]:
        assert not reply.get('partial')
        if reply.get('base') is None:
            files.clear()
        else:
            assert previous == reply['base']
        for k in reply.get('removed', []):
            assert k in files and k not in reply['material']
            del files[k]
        files.update(reply['material'])
        assert set(reply.get('absent', [])).isdisjoint(files)
        previous = reply['revision']
    assert previous == s.jobs['revision'] and files == s.jobs['visible']
    TOTAL['reconstructed'] += 1
    TOTAL['delta' if view['anchors'] else 'self_contained'] += 1
    return packet


def cold(s):
    d = reconstruct(s, s.step())
    assert d['base'] is None and d['material'] == s.jobs['visible']
    return d


def business():
    for track, name in [('tag', 'runA1'), ('plugin', 'run1_d')]:
        submitted = old(name)
        with session(track) as s:
            previous = {}
            for phase, raw in enumerate(submitted, 1):
                s.request()
                packet = reconstruct(s, s.step())
                assert packet['base'] == (phase - 1 or None)
                live = s.jobs['visible']
                assert packet['material'] == {k: v for k, v in live.items() if previous.get(k) != v}
                assert set(packet.get('removed', [])) == previous.keys() - live.keys()
                assert packet['state'] == ('initial' if phase == 1 else 'verified' if phase == 2 else 'review')
                assert ('prior' in packet) == (phase == 2)
                if phase == 2:
                    prior = packet['prior']
                    assert prior['revision'] == 1 and prior['record'] == {
                        k: submitted[0][k] for k in ('action', 'songCount')}
                    assert set(prior['refs']) == set(submitted[0]['refs']) and prior['rev']
                if track == 'tag' and phase == 4:
                    assert packet['removed'] == packet['absent'] == ['actor.txt']
                previous = dict(live)
                s.request()
                s.advance(raw)
                TOTAL['historical_phases'] += 1
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.advance(dict(old()[0], songCount=999))
        s.request()
        d = reconstruct(s, s.step())
        assert 'prior' not in d and d['state'] == 'review'


def missing_context():
    cases = ('compact memory trigger path thread turn unfinished no_input orphan duplicate_call '
             'duplicate_output wrong_name wrong_args reverse clipped repr stale_hash request_none '
             'origin_undone origin_type first_dynamic first_material gap reverse_chain '
             'read_incomplete read_relabelled deeply_nested').split()
    for case in cases:
        with session() as s:
            r0 = s.request()
            if case.startswith('read_'):
                s.call('read_public', {'files': ['*']})
            else:
                cold(s)
            if case in ('first_dynamic', 'first_material', 'gap', 'reverse_chain'):
                s.request()
                s.advance(old()[0])
                s.request()
                assert reconstruct(s, s.step())['base'] == 1
            body = deepcopy(s.output)
            event = s.r['dynamic'][0]
            alternate = {
                'memory': dict(request_kind='memory'), 'trigger': dict(turn_trigger='other'),
                'path': dict(agent_path='/second'), 'thread': dict(thread_id='other'),
                'turn': dict(turn_id='elsewhere')
            }.get(case)
            if case == 'no_input': body = []
            if case == 'orphan': body = body[1:]
            if case == 'duplicate_call': body.append(body[0])
            if case == 'duplicate_output': body.append(body[1])
            if case == 'wrong_name': body[0]['name'] = 'read_public'
            if case == 'wrong_args': body[0]['arguments'] = '{"op":"list"}'
            if case == 'deeply_nested': body[0]['arguments'] = '[' * 1500 + '1' + ']' * 1500
            if case == 'reverse': body.reverse()
            if case == 'clipped': body[1]['output'] = body[1]['output'][:-1]
            if case == 'repr': body[1]['output'] += ' '
            if case == 'origin_undone': r0.pop('done')
            if case == 'origin_type': r0['actions'][0]['type'] = 'message'
            if case == 'first_dynamic': event['ok'] = False
            if case == 'first_material':
                event['result']['material']['counts.txt'] = 'old'
                body[1]['output'] = js(event['result'])
            if case == 'gap': body = body[:-2]
            if case == 'reverse_chain': body = body[-2:] + body[:-2]
            if case == 'read_incomplete':
                event['result'].pop('approved')
                body[1]['output'] = js(event['result'])
            if case == 'read_relabelled':
                event['args']['files'] = ['actor.txt']
                body[0]['arguments'] = js(event['args'])
            r = s.request(body=body, alternate=alternate, compact=case == 'compact', done=case != 'unfinished')
            if case == 'stale_hash': r['request']['input_hash'] = 'stale'
            if case == 'request_none': r['request'] = None
            try:
                cold(s)
            except Exception as ex:
                raise AssertionError(case) from ex
            TOTAL['incomplete_contexts'] += 1


def routes():
    with session() as s:
        s.request()
        all_public = s.call('read_public', {'files': ['*']})
        s.request()
        s.step('list')
        s.request()
        s.step('open', path='note.txt')
        s.request()
        assert reconstruct(s, s.step())['material'] == {}
        s.request()
        s.advance(old()[0])
        s.request()
        d = reconstruct(s, s.step())
        assert d['base'] == all_public['revision'] and set(d['material']) == {'filter.txt'}
        s.request()
        s.call('read_public', {'files': ['*']})
        s.request(body=s.output[-2:])
        assert reconstruct(s, s.step())['base'] == 2
    for mode in ('partial', 'absent', 'unseen'):
        with session() as s:
            s.request()
            files = ['*'] if mode == 'unseen' else ['note.txt'] if mode == 'partial' else [
                *s.jobs['visible'], 'absent.txt']
            s.call('read_public', {'files': files}, perform=mode != 'unseen')
            s.request()
            cold(s)
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.operator.stop()
        s.operator.start()
        s.designate()
        s.request()
        cold(s)
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.call('submit_revision', old()[0])
        s.operator.adapter = Policy.approved(s.operator.scope, 'tag', edition='v2')
        s.index()
        s.request()
        d = cold(s)
        assert d['state'] == 'review' and 'prior' not in d
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.advance(old()[0])
        s.request()
        q = next(x for x in s.step('list')['items'] if x.get('kind') == 'handoff')
        s.operator.finish(s.thread, s.turn, 'End of local review.')
        s.request()
        for a in [dict(op='next'), dict(op='open', id=q['id'])]:
            out = s.call('g_evidence', a, successful=False)
            assert out['status'] == 'unavailable' and 'record' not in out
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.advance(old()[0])
        s.designate('Different purpose within the same public project.')
        s.request()
        d = cold(s)
        assert 'prior' not in d
        s.request()
        s.designate()
        s.request()
        assert 'prior' not in cold(s)



def dispatch(s, row, name, concurrent=1):
    args = {'op': 'next'}
    row.setdefault('actions', []).append(dict(type='function_call', name='g_evidence', call_id=name))
    s.calls[name] = ('g_evidence', args, row['metadata'], s.jobs['revision'], concurrent)
    return dict(tool='g_evidence', threadId=s.thread, turnId=s.turn, callId=name, arguments=args)


def interleaved():
    with session() as s:
        s.request()
        cold(s)
        delayed = dispatch(s, s.request(body=[]), 'delayed')
        dispatch(s, s.request(), 'other')
        ok, reply = s.dynamic(delayed)
        assert ok and reply['base'] is None and reply['material'] == s.jobs['visible']
        assert s.operator.issuing is None
        TOTAL['delayed_calls'] += 1
    with session() as s:
        s.request()
        cold(s)
        row = s.request()
        count = 5
        requests = [dispatch(s, row, f'parallel_{i}', count) for i in range(count)]
        ready = Barrier(count)

        def execute(q):
            ready.wait(timeout=15)
            return s.dynamic(q)

        with ThreadPoolExecutor(max_workers=count) as pool:
            results = list(pool.map(execute, requests))
        full = s.jobs['visible']
        assert all(ok and (d['base'], d['material']) in [(1, {}), (None, full)] for ok, d in results)
        assert sum(d['base'] == 1 for _, d in results) == 1
        assert s.operator.issuing is None
        events = s.r['dynamic'][-count:]
        assert set(v['id'] for v in events) == {r['callId'] for r in requests}
        for ev in events:
            s.output.extend([dict(type='function_call', name=ev['tool'], call_id=ev['id'], arguments=js(ev['args'])),
                             dict(type='function_call_output', call_id=ev['id'], output=js(ev['result']))])
        s.request()
        d = reconstruct(s, s.step())
        assert d['base'] == 1 and d['material'] == {}
        TOTAL['parallel_calls'] += count


def changed_sources():
    with session(None) as s:
        short = {'small.txt': '原始文本\n', 'large.txt': 'early'}
        put(s, 1, short)
        s.designate('Follow public changes.')
        s.request()
        cold(s)
        long_text = '常\t😀' * 3200
        put(s, 2, {**short, 'large.txt': long_text})
        s.index()
        s.request()
        partial = s.step()
        assert partial['base'] == 1 and partial['partial'] and partial['pending_count'] == 1
        assert not partial['material'] and len(js(partial).encode()) <= MAX_RETURN
        rev = partial['pending']['large.txt']
        text = ''
        while len(text) < len(long_text):
            s.request()
            page = s.step('open', path='large.txt', rev=rev, offset=len(text))
            assert page['rev'] == rev and page['offset'] == len(text) and page['text']
            text += page['text']
            assert page['next_offset'] == (len(text) if len(text) < len(long_text) else None)
            TOTAL['long_pages'] += 1
        assert text == long_text
        s.request()
        reset = s.step()
        assert reset['base'] is None and reset['partial'] and reset['material'] == {'small.txt': short['small.txt']}
        put(s, 3, short)
        s.index()
        s.request()
        s.call('g_evidence', dict(op='open', path='large.txt', rev=rev, offset=8192), successful=False)
        s.request()
        cold(s)
    with session() as s:
        s.request()
        cold(s)
        s.request()
        s.advance(old()[0])
        s.request()
        assert reconstruct(s, s.step())['state'] == 'verified'
        files = dict(s.jobs['visible'])
        for i, rules in enumerate((None, 'Unknown rules', files[HIST]), 3):
            changed = {k: v for k, v in files.items() if k != HIST}
            if rules is not None:
                changed[HIST] = rules
            put(s, i, changed)
            s.index()
            s.request()
            d = cold(s)
            assert 'prior' not in d and d['state'] == 'review'
            if i < 5:
                assert d['unresolved']
            TOTAL['policy_transitions'] += 1
    with session() as s:
        s.request()
        cold(s)
        s.request()
        path = s.b.work / 'evidence' / 'note.txt'
        data = path.read_bytes()
        path.chmod(0o600)
        path.write_bytes(b'changed')
        before = len(s.r['v4r3']['views'])
        try:
            s.step()
        except ValueError as ex:
            assert 'publication' in str(ex)
        else:
            raise AssertionError('unpublished change was allowed')
        assert len(s.r['v4r3']['views']) == before and s.operator.issuing is None
        path.write_bytes(data)
        s.request(body=[])
        cold(s)
        TOTAL['drift_recovery'] += 1


def long_chain():
    # The synthetic fixture bypasses the actual host's <120 request guard.
    # This deliberately measures just the component's own MAX_LINKS bound.
    assert MAX_LINKS == 128
    with session(None) as s:
        resets = []
        for i in range(1, MAX_LINKS + 5):
            current = {'always.txt': 'fixed', 'epoch.txt': str(i)}
            if i % 4:
                current['returns.txt'] = 'same text'
            if i % 5 == 0:
                current['pulse.txt'] = '间歇数据'
            put(s, i, current)
            if i == 1:
                s.designate('Rebuild each published version.')
            else:
                s.index()
            s.request()
            d = reconstruct(s, s.step())
            if d['base'] is None:
                resets.append(i)
            else:
                assert d['base'] == i - 1
            assert len(s.r['v4r3']['views'][-1]['anchors']) == (i - 1) % MAX_LINKS
            TOTAL['depth_phases'] += 1
        assert resets == [1, MAX_LINKS + 1]


def main():
    for fn in (business, missing_context, routes, interleaved, changed_sources, long_chain):
        fn()
    print(json.dumps(dict(TOTAL), ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
