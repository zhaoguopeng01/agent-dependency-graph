"""Extract the sealed v1 comparison offline. Run with --build once, then without it.

Only read v1 data. Never import the old runner or make requests. Token lengths
are the frozen o200k_base measurements. Costs come from individual receipts.
"""
import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'C_P2_Django_v1'
OUTPUT = HERE / 'prior.json'
MANIFEST_SHA = '63d052ea73b6f5f897d7e9c546f3440aa7e389ffd82e28f2e0fa44373055eb67'
ARMS = ('B3', 'B4', 'G0', 'G2', 'G3')
LIMITS = dict(total=128000, packet=16384, body=4096)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frozen_hash(value):
    return digest(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode())


def check(ok, where):
    if not ok:
        raise ValueError(f'v1 verification failed at {where}')


class Archive:
    def __init__(self):
        data = (SOURCE / 'SHA256SUMS').read_bytes()
        check(digest(data) == MANIFEST_SHA, 'SHA256SUMS')
        self.hashes = {path: sha for sha, path in
                       (line.split('  ', 1) for line in data.decode().splitlines())}
        self.threads = set()

    def read(self, name):
        path = SOURCE / name
        check(path.resolve().is_relative_to(SOURCE.resolve()), name)
        raw = path.read_bytes()
        check(digest(raw) == self.hashes[name], name)
        return json.loads(raw)

    def costs(self, folder, result, measures):
        bills = result['bills']
        fees = {}
        for bill in bills:
            part = bill['part']
            receipt = self.read(f'{folder}/{part}/usage.json')
            check(bill == dict(part=part, **receipt), (folder, part, 'receipt'))
            check(part not in fees and bill['thread'] not in self.threads, (folder, part))
            self.threads.add(bill['thread'])
            fees[part] = bill['input'] + bill['output']
        files = {p.parent.name for p in (SOURCE / folder).glob('*/usage.json')}
        check(files == set(fees), (folder, 'usage files'))
        stats = {key: sum(b[key] for b in bills)
                 for key in ('input', 'output', 'reason', 'cached', 'wall', 'retries')}
        stats.update(n=len(bills), tokens=sum(fees.values()), wall=round(stats['wall'], 2))
        check(stats == measures and result['total'] == stats['tokens'], (folder, 'cost'))
        return fees


def history(stage, ids):
    return sorted({k for k in ids if stage == 2 and k.startswith('1')})


def check_parent(archive, i, arm, result):
    """v1 computed prev_hash *after* running. B4 shared nested metadata."""
    parent = f'runs/T1/{arm}/result.json'
    check(result['parent'] == (archive.hashes[parent] if i == 2 else None), (i, arm, 'parent'))
    prior = archive.read(parent)['state'] if i == 2 else None
    before = frozen_hash(prior)
    if before == result['prev_hash']:
        return None
    check((i, arm) == (2, 'B4'), (i, arm, 'prev_hash'))
    # Reconstruct the observed metadata writes on an in-memory copy only.
    units = {u['id']: u for u in prior['store']['units']}
    changed = set()
    for bill in result['bills']:
        if bill['part'].startswith('encode'):
            raw = archive.read(f"runs/T2/B4/{bill['part']}/try1/answer.json")['raw']
            for item in json.loads(raw['choices'][0]['message']['content'])['supersede']:
                key = item['unit_id']
                if key in units:
                    units[key]['metadata']['superseded_reason'] = item['reason']
                    changed.add(key)
    prompt = archive.read('runs/T2/B4/maintain/request.json')['messages'][0]['content']
    rechecked = []
    for key, unit in units.items():
        prefix = unit['content'] + '\n  ↳ trigger: '
        if prefix in prompt and not unit['metadata'].get('recheck_reasons'):
            unit['metadata']['recheck_reasons'] = [prompt.split(prefix, 1)[1].splitlines()[0]]
            rechecked.append(key)
    check(frozen_hash(prior) == result['prev_hash'], 'B4 shared metadata reconstruction')
    return dict(frozen_state_sha256=before, recorded_prev_hash=result['prev_hash'],
                superseded=sorted(changed), rechecked=rechecked,
                explanation='T1 文件哈希一致。旧版在 T2 调用后计算 prev_hash，重放共享元数据改动后与记录相符。')


def extract(archive, i, arm, row, extra, trace, metrics):
    folder = f'runs/T{i}/{arm}'
    probe = f'uncut/T{i}/{arm}'
    result = archive.read(f'{folder}/result.json')
    follow = archive.read(f'{probe}/result.json')
    issue = row['issue']
    check(row['path'] == f'{folder}/result.json' and
          row['sha'] == follow['parent'] == archive.hashes[row['path']], folder)
    check(result['method'] == follow['arm'] == arm and result['stage'] == row['stage'] == i
          and result['issue'] == extra['main_issue'] == issue, (folder, 'pair'))
    anomaly = check_parent(archive, i, arm, result)
    fees = archive.costs(folder, result, metrics['main'])
    more = archive.costs(probe, follow, metrics['supplement'])
    check(fees == trace['fees'] and row['total'] == result['total'] == row['maint'] == metrics['maint']
          and row['reader'] == 0 and 'reader' not in fees, (folder, 'main fees'))
    check(extra['amount'] == follow['total'] == metrics['reader'] == more.get('reader', 0)
          and extra['all'] == metrics['combined'] == row['total'] + follow['total'], probe)

    state = result['state']
    packet = state['packet'] if state else None
    selected = [doc['id'] for doc in packet['docs']] if packet else []
    size = result['packet_tokens']
    over = None if size is None else max(0, size - LIMITS['packet'])
    budget_over = max(0, result['total'] - LIMITS['total'])
    check(follow['packet_sha'] == (frozen_hash(packet) if packet else None), (probe, 'packet'))
    # trace_1 records G0's internal list, including command1. The actual
    # packet already carries the task separately. Keep both representations.
    internal = (i, arm) == (1, 'G0')
    traced = [k for k in trace['selected'] if k != 'command1'] if internal else trace['selected']
    check(selected == row['ids'] == traced and
          len(set(selected)) == len(selected) == metrics['num_docs'], (folder, 'selected'))
    check(size == row['packet'] == metrics['packet'] and over == trace['over'] == metrics['excess']
          and trace['doc_only'] == metrics['documents'], (folder, 'length'))
    check(row['read'] == trace['reread'] and
          history(i, row['read']) == trace['old_read'] == metrics['old_read'] and
          history(i, selected) == trace['old_candidate'] == metrics['old_selected'], (folder, 'history'))
    check((issue == 'budget' and budget_over and not state and size is None) or
          (issue == 'hold' and state['hold'] and not budget_over) or
          (issue == 'over_packet' and over and not state['hold'] and not budget_over), folder)
    check(not trace['issued'] and result['answer'] is None and result['body_tokens'] is row['body'] is None
          and not row['used'] and not trace['old_sent'] and not trace['old_used']
          and row['V'] is metrics['V'] is False and row['A'] is metrics['A'] is False, (folder, 'V/A'))
    # In G0 hold, selected lists the dispute attachments, not an issued packet.
    main = {k: row[k] for k in ('issue', 'V', 'A', 'packet', 'body', 'maint', 'reader', 'total',
                                'prefetch', 'used', 'path', 'sha')}
    main.update({k: trace[k] for k in ('issued', 'reread', 'old_read', 'old_sent',
                                      'old_used', 'doc_only', 'note', 'over')})
    main.update(selected=selected, num_docs=len(selected), old_selected=metrics['old_selected'], old_in_citations=[],
                budget_over=budget_over, fees=fees, usage=metrics['main'],
                packet_role={'budget': 'absent', 'hold': 'dispute_only', 'over_packet': 'candidate'}[issue])
    for key in ('blocks', 'engine_selected', 'additional_by_backtracking'):
        if key in trace:
            main[key] = trace[key]
    if internal:
        main['engine_selected'] = trace['selected']
    if anomaly:
        main['prev_hash_audit'] = anomaly

    answer = follow['answer']
    sent = answer is not None
    check(follow['kind'] == extra['mode'] == metrics['kind'] ==
          ('supplement' if sent else 'no_candidate') and sent == (issue == 'over_packet'), probe)
    check(follow['size'] == metrics['size'] and
          (0 < follow['size'] <= LIMITS['body'] if sent else follow['size'] is None), (probe, 'size'))
    used = answer['used'] if sent else []
    cited = sorted({k for source in answer['sources'] for k in source['refs']}) if sent else []
    check(used == extra['used'] and len(set(used)) == metrics['stated_used']
          and len(cited) == metrics['cited'] and history(i, used) == metrics['old_used']
          and history(i, cited) == metrics['old_in_citations']
          and sorted((set(used) | set(cited)) - set(selected)) == extra['missing'] == metrics['missing'],
          (probe, 'citations'))
    native = all(row['assessment']['V']) and row['assessment']['extraV']
    passed = sent and all(extra['detail']['A']) and extra['detail']['extraA'] and not extra['issue']
    check(native == row['nativeV'] == metrics['uncapped_V']
          and passed == extra['score'] == metrics['uncapped_A'], (probe, 'ratings'))
    diagnostic = dict(kind=follow['kind'], issued=sent, nativeV=native,
                      A=passed if sent else None, size=follow['size'], used=used, cited=cited,
                      old_used=history(i, used), old_in_citations=history(i, cited),
                      reader=follow['total'], combined=extra['all'], usage=metrics['supplement'],
                      path=f'{probe}/result.json', code=metrics['code'])
    return main, diagnostic


def summarize(pairs):
    main, diagnostic = zip(*pairs)
    return dict(
        main=dict(n=len(main), **{k: sum(r[k] for r in main)
                  for k in ('issued', 'V', 'A', 'maint', 'reader', 'total', 'budget_over')},
                  issues={v: sum(r['issue'] == v for r in main) for v in ('over_packet', 'budget', 'hold')},
                  calls=sum(r['usage']['n'] for r in main)),
        diagnostic=dict(issued=sum(r['issued'] for r in diagnostic),
                        nativeV_sent=sum(r['issued'] and r['nativeV'] for r in diagnostic),
                        A=sum(r['A'] is True for r in diagnostic),
                        reader=sum(r['reader'] for r in diagnostic),
                        calls=sum(r['usage']['n'] for r in diagnostic)),
        combined=sum(r['combined'] for r in diagnostic))


def collect():
    archive = Archive()
    pins = archive.read('lock.json')['pins']
    measures = archive.read('measures.json')
    main, diagnostic, pairs = {}, {}, {}
    for i in (1, 2):
        t = f'T{i}'
        for signed, key in ((f'approved_{i}.json', 'ok'), (f'uncut/accepted_{i}.json', 'checked')):
            approval = archive.read(signed)
            check(approval[key] and all(archive.hashes[k] == v for k, v in approval['files'].items()), signed)
        traces = archive.read(f'trace_{i}.json')['arms']
        rows = archive.read(f'ratings_{i}.json')['rows']
        extra = archive.read(f'uncut/ratings_{i}.json')['rows']
        by_arm = {r['arm']: r for r in rows}
        by_arm_extra = {r['arm']: r for r in extra}
        check(len(rows) == len(extra) == len(ARMS) and
              set(ARMS) == by_arm.keys() == by_arm_extra.keys() == traces.keys() == measures[t].keys(), t)
        main[t], diagnostic[t] = {}, {}
        for a in ARMS:
            pairs[t, a] = extract(archive, i, a, by_arm[a], by_arm_extra[a], traces[a], measures[t][a])
            main[t][a], diagnostic[t][a] = pairs[t, a]
    b4 = main['T2']['B4']
    residual = archive.read('residual_B4.json')
    check(residual['not_committed'] and residual['parent'] == b4['sha']
          and residual['after'] == b4['total'] == residual['before'] + b4['fees'][residual['last_part']]
          and residual['selected'] == [doc['id'] for doc in residual['packet']['docs']], 'B4 residual')
    separate = {k: residual[k] for k in ('not_committed', 'before', 'after', 'last_part', 'selected', 'size')}
    separate.update(issued=False, num_docs=len(separate['selected']), old_selected=history(2, separate['selected']),
                    over=max(0, separate['size'] - LIMITS['packet']))
    summary = dict(all=summarize(pairs.values()),
                   stages={t: summarize([pairs[t, a] for a in ARMS]) for t in main},
                   arms={a: summarize([pairs[t, a] for t in main]) for a in ARMS})
    return dict(source=SOURCE.name, manifest_sha256=MANIFEST_SHA, model=pins['model'], budget=LIMITS,
                notes=['仅供事后对照，不进入维护、撰稿或盲评。原长度沿用冻结的 o200k_base 计量。',
                       '主成本按每次输入加输出计算，含缓存输入与失败请求。交接包长度不另外计费。',
                       '主结果 V 和 A 为预算内交接与成稿。停写时 selected 仅列争议件，B4 复原件另列。',
                       '诊断 nativeV 沿用原语义评分，A 只统计实际追加成稿。未送写为 null，合计 combined 含主成本。'],
                summary=summary, main=main, diagnostic=diagnostic, residual_B4=separate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', action='store_true', help='create prior.json only when absent')
    args = parser.parse_args()
    data = collect()
    encoded = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()
    if args.build and not OUTPUT.exists():
        with OUTPUT.open('xb') as stream:
            stream.write(encoded)
    if not OUTPUT.is_file() or OUTPUT.read_bytes() != encoded:
        raise SystemExit('prior.json missing or changed. Use --build only to create a missing file.')
    print('prior.json verified', digest(encoded), data['summary']['all'])


if __name__ == '__main__':
    main()
