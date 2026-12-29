"""G3 T3 paired offline replay. --build creates ablation.json once, otherwise verify it."""
import sys
sys.dont_write_bytecode = True
import argparse
import inspect
import json
from unittest.mock import patch

import t3_run as t
import adapters
import g3

G = t.g
HERE = t.ROOT
OUT = HERE / 'ablation.json'
ORIGINAL = '    watch=set().union(*(bykey[k]for k in touched))'
DISABLED = '    watch=set()'


class DifferentInput(Exception):
    """Replay must stop before reading a reply to a different request."""


def without_watch():
    # Keep bykey membership for key validation and reverse for the touched log.
    source = inspect.getsource(g3.network)
    assert source.count(ORIGINAL) == 1 and adapters.network is g3.network
    branch = source.replace(ORIGINAL, DISABLED)
    namespace = vars(g3).copy()
    exec(compile(branch, '<offline G3 without watch>', 'exec'), namespace)
    return namespace['network']


def ids(rows):
    return {u for row in rows for u in g3.reference(row)}


def factor(history, box):
    # G3 sees current F as part of the prior catalogue. Incoming contains only D.
    prior = history['archive'] + box['raw']
    archive = prior + box['docs']
    assert len({d['id'] for d in archive}) == len(archive)
    active = g3.active_ids(archive)
    replaced = g3.active_ids(prior) - active
    events = history['events']
    bykey, reverse = g3.link_view(events, archive)
    touched = {key for u in replaced for key in reverse[u]}
    cached = ids(events[-1]['items'])
    watch = {u for key in touched for u in bykey[key]}
    rules = {d['id'] for d in prior if d['role'] in ('工作指示', '通用规范')}
    base = ((cached | rules) & active) | replaced
    full = base | (watch & active)
    extra = full - base
    old = {d['id'] for d in history['archive']}
    dropped = ids(events[0]['items']) - cached
    # Strip the version for a diagnostic count only, never for actual selection.
    names = {d['file'] for d in prior}
    suffix = {f.partition('/')[2] for f in names}
    exact = [d['id'] for d in box['docs'] if d['file'] in names]
    same_path = [d['id'] for d in box['docs'] if d['file'].partition('/')[2] in suffix]
    assert len(exact) >= len(replaced)
    return dict(
        incoming_D=len(box['docs']), prior_F_and_D_including_current_F=len(prior),
        prior_version_prefixes=sorted({d['file'].split('/')[0] for d in history['archive']}),
        incoming_version_prefixes=sorted({d['file'].split('/')[0] for d in box['docs']}),
        exact_file_matches=exact, matches_if_version_stripped_for_diagnostics_only=same_path,
        replaced=sorted(replaced), touched=sorted(touched),
        previous_union=sorted(cached), rules=sorted(rules), watch=sorted(watch),
        prefetch=sorted(full), prefetch_without_watch=sorted(base),
        extra_ids=sorted(extra), extra_historical_ids=sorted(extra & old),
        T1_packet_absent_from_T2=sorted(dropped),
        extra_from_T1_absent_from_T2=sorted(dropped & extra),
        historical_ids=old, dropped=dropped)


def replay(i, *, ablated=False, expected=None):
    ctl = t if i == 3 else t.old
    home = ctl.RUN / f'T{i}' / 'G3'
    assert (home / 'result.json').is_file()
    trace = []
    original_call = t.v.call

    def checked(folder, prompt, schema, live, bills):
        assert not live and folder.parent == home
        req = G.bridge.request('G', prompt, schema)
        data = (G.fmt(req) + '\n').encode('utf8')
        disk = folder / 'request.json'
        saved = disk.read_bytes() if disk.exists() else None
        record = dict(step=folder.name, file_sha256=G.sha(saved) if saved is not None else None,
                      replay_sha256=G.sha(data), byte_length=len(data), bytes_equal=data == saved,
                      prompt_tokens=t.count(prompt), reused=False)
        trace.append(record)
        if expected is not None and folder.name == 'maintain':
            payload = json.loads(prompt.rsplit('\n', 1)[-1])
            fetched = [d['id'] for d in payload['前期原件']]
            assert sorted(fetched) == expected
            record['prefetch_in_request_order'] = fetched
        if data != saved:
            if ablated:
                raise DifferentInput
            raise AssertionError(('original request drift', i, folder.name))
        raw = original_call(folder, prompt, schema, False, bills)
        fee = bills[-1]
        assert fee['request_sha256'] == t.h(req)
        reply = folder / f"try{fee['retries']+1}" / 'answer.json'
        record.update(reused=True, response_sha256=t.sha(reply),
                      input=fee['input'], output=fee['output'])
        return raw

    def check_only(path, obj, live):
        assert not live and path == home / 'result.json'
        if not ablated:
            assert (G.fmt(obj) + '\n').encode('utf8') == path.read_bytes(), path

    network = without_watch() if ablated else g3.network
    with patch.object(adapters, 'network', network), patch.object(t.v, 'call', checked), \
            patch.object(ctl, 'stable', check_only):
        try:
            result = ctl.step(i, 'G3', False)
        except DifferentInput:
            return None, trace
    assert [r['step'] for r in trace] == [b['part'] for b in result['bills']]
    return result, trace


def totals(data):
    x, y = (sum(b[k] for b in data['bills']) for k in ('input', 'output'))
    assert x + y == data['total']
    return dict(input=x, output=y, total=x+y)


def outcome(result, historical, dropped):
    # A local fallback to the entire archive is not a delivery to the reader.
    submitted = any(b['part'] == 'reader' for b in result['bills'])
    final_ids = (result['final'] or {}).get('ids', [])
    sent = set(final_ids) if submitted else set()
    state = result['state'] or {}
    return dict(initial_candidate_tokens=(result['feedback'] or {}).get('initial', {}).get('tokens'),
                final_candidate_tokens=(result['final'] or {}).get('tokens'),
                final_candidate_count=len(final_ids),
                packet_limit=t.PACK, fallback=state.get('fallback'), unseen=state.get('unknown'),
                issue=result['issue'], reader_sent=submitted, answer_present=result['answer'] is not None,
                delivered_historical_ids=sorted(historical & sent),
                delivered_T1_absent_from_T2=sorted(dropped & sent))


def run():
    assert G.read(t.LOCK)['pins'] == t.pins3()
    a, hist1 = replay(1)
    b, hist2 = replay(2)
    assert a['state']['events'] == b['state']['events'][:-1]
    for row in (a, b):
        assert ids(row['state']['events'][-1]['items']) == set(row['final']['ids'])
    facts = factor(b['state'], G.read(HERE / 'inputs/T3.json'))
    historical, dropped = facts.pop('historical_ids'), facts.pop('dropped')
    actual, trace = replay(3, expected=facts['prefetch'])
    altered, alt = replay(3, ablated=True, expected=facts['prefetch_without_watch'])
    state = actual['state']
    if state:
        assert state['events'][:-1] == b['state']['events']
        assert state['prefetch'] == facts['prefetch']
        for k in ('touched', 'replaced'):
            assert state['events'][-1][k] == facts[k]
        facts.update(manual_request=state['requested'],
                     historical_input=sorted(historical.intersection(state['reread'])),
                     T1_absent_from_T2_in_input=sorted(dropped.intersection(state['reread'])))
    history_cost = a['total'] + b['total']
    report = dict(
        design='仅在 T3 将 watch 置空。T1、T2 使用统一反馈版 G3 原轨迹，保留上一期引用并集、规则、换版件、触及事项记录及全部验证逻辑。',
        lock=t.sha(t.LOCK), g3=t.sha(g3.P/'g3.py'), change=[ORIGINAL, DISABLED],
        fixed_history=[dict(stage=x['stage'], state=t.h(x['state']), cost=totals(x), requests=y)
                       for x, y in [(a, hist1), (b, hist2)]],
        previous_state=actual['prev_hash'], input=actual['box'], factors=facts,
        actual_requests=trace, without_watch_requests=alt,
        actual_cost=totals(actual), actual_cumulative=history_cost+actual['total'],
        actual_outcome=outcome(actual, historical, dropped), actual_result=t.h(actual),
        new_model_calls=0, new_billed_tokens=0)
    if altered is None:
        report.update(first_difference=alt[-1]['step'], all_requests_byte_equal=False,
                      comparison=None, conclusion='首个不同请求处停止，未沿用该请求及后续原答，不估计后续状态、交付或总费用。')
        return report
    comparison = {}
    for field in ['initial_packet', 'feedback', 'first_selection', 'reselection', 'state',
                  'final', 'answer', 'issue', 'requests', 'bills']:
        x, y = actual[field], altered[field]
        comparison[field] = dict(actual=t.h(x), without_watch=t.h(y), equal=G.fmt(x) == G.fmt(y))
    x, y = (z['state']['packet'] if z['state'] else None for z in (actual, altered))
    comparison['packet'] = dict(actual=t.h(x), without_watch=t.h(y), equal=G.fmt(x) == G.fmt(y))
    report.update(all_requests_byte_equal=trace == alt, comparison=comparison,
                  without_watch_outcome=outcome(altered, historical, dropped),
                  without_watch_result=t.h(altered), full_result_equal=G.fmt(actual) == G.fmt(altered),
                  without_watch_cost=totals(altered), without_watch_cumulative=history_cost+altered['total'],
                  actual_minus_without_watch={k: v-totals(altered)[k] for k,v in totals(actual).items()})
    if (not facts['exact_file_matches'] and trace == alt and report['full_result_equal']
            and actual['issue'] == 'over_packet' and actual['reselection'] is not None
            and not report['actual_outcome']['reader_sent']):
        report['conclusion'] = ('冻结代码以完整 file 识别换版，版本前缀不同。本期无同名换版，无事项触发反查，'
                                '反查额外输入为零。真实请求逐字节相同，沿用原答后状态、候选包、停止条件与计费一致。'
                                '两支复选后均因候选包超限，未向撰稿人交接。此处仅离线复算同一轨迹，不能推断反查普遍无效或历史原件没有价值。')
    else:
        report['conclusion'] = '仅对相同请求复用原答。逐项结果见 comparison，不推断独立重跑效果。'
    return report


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions are required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', action='store_true')
    args = parser.parse_args()
    if args.build and OUT.exists():
        raise FileExistsError(OUT)
    with patch.object(G.bridge.gpt_api, 'complete', side_effect=AssertionError('offline only')):
        result = run()
    content = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf8')
    if args.build:
        with OUT.open('xb') as fp:
            fp.write(content)
    assert OUT.read_bytes() == content, OUT
    print(result['conclusion'])
