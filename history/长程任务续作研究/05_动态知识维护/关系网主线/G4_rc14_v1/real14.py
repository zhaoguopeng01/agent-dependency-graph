"""Read-only S240422ed replay and a separate check of the cited Swope measurements.

Only recorded edits are executed.  No session, inference, new submission or grade.
The explicit references below are a manual audit key, never sent to capture().
"""
from decimal import Decimal, localcontext
import json

from local14 import *
from network14 import Network14


ARCHIVE = HERE14.parent / 'G4_rc8_S240422ed_v1'
SEAL = '52baf085a8bfcc560af8c4a1ad16ffb2a6a24b0f49f3665095dc42a8aebb5f7c'
REFERENCES = {
    'record.md': {5: '36421:3–25', 7: '36402:7–16 36328:7–15'},
    'data.md': {
        19: '36273:13–20 36298:12–20', 21: '36278:15–51 36301:4–18',
        31: '36308:16–19', 34: '36310:20–22 36314:3–11 36311:5–12',
        37: '36351:13–18', 38: '36371:5–9', 39: '36331:3–7',
        40: '36332:15–38 36347:5–7', 42: '36421:9–23',
        53: '36402:13–16', 54: '36328:14–15'}}
POINT = 'record.md#7'
HIDDEN = 'data.md#54'
CHECK = 'checks/Swope'
COMPUTED = 'checks/bytes'


def replay():
    """Bind the recorded edit, actual output bytes, receipts and old blind check."""
    manifest = ARCHIVE / 'SHA256SUMS'
    require(pin(manifest) == SEAL, 'unsealed archive')
    for line in manifest.read_text().splitlines():
        digest, name = line.split('  ', 1)
        require(pin(ARCHIVE / name) == digest, name)
    from writer_s import apply_edits

    p = ARCHIVE / 'runs/T6/G'
    start = read(p / 'start.json')
    sources = {r['id']: r for t in range(1, 7)
               for r in read(ARCHIVE / f'archive/T{t}.json')['arrival']}
    require(len(sources) == 90 and {k: fp(v) for k, v in sources.items()} == start['versions'],
            'T6 input version')
    q = read(p.parent / 'quality_pass.json')
    r = read(p / 'result.json')
    require(q['ok'] and r['arm'] == 'G' and r['stage'] == 6 and r['status'] == 'submitted'
            and all(pin(p / f'{name}.json') == r[key] for name, key in
                    [('start', 'input'), ('handoff', 'packet'), ('steps', 'steps'), ('state', 'state')])
            and r['parent'] == pin(ARCHIVE / 'runs/T5/G/result.json'), 'receipt mismatch')
    prior = {f.name: f.read_text() for f in sorted((ARCHIVE / 'runs/T5/G/files').glob('*.md'))}
    require({k: sha(v) for k, v in prior.items()} == read(ARCHIVE / 'runs/T5/G/result.json')['delivered'],
            'wrong T5 manuscript')
    reads, final = [x for x in r['model'] if x['role'] == 'write']

    def recorded(call):
        c = p.parent / 'calls' / call['key']
        req = read(c / 'request.json')
        meta = read(c / 'visibility.json')
        # The archived request serializer retains insertion order.
        digest = sha(json.dumps(req, ensure_ascii=False, separators=(',', ':')))
        require(meta['role'] == 'write' and digest == call['request_sha256'] == meta['request']
                and fp([6, meta['role'], digest, meta['visible']]) == call['key'], 'request drift')
        raw = read(c / 'try1/answer.json')['raw']
        return req['messages'][0]['content'], json.loads(raw['choices'][0]['message']['content'])

    initial, operations = recorded(reads)
    prompt, answer = recorded(final)
    packet = read(p / 'handoff.json')
    steps = read(p / 'steps.json')
    log, = steps['log']
    require(initial == packet['opening'] and not operations['submit'] and not operations['edits']
            and operations['ops'] == log['ops'] == ['HISTORY T5', 'READ 36328 36410']
            and not log['queued'] and log['page'] in prompt and answer['submit'] and not answer['ops'],
            'wrong input context')
    seen = sorted(set(packet['shown']) | set(log['ops'][1].split()[1:]))
    for k, positions in {'36402': [9, 16], '36328': [13, 15], '36410': [5]}.items():
        for i in positions:
            require(f"{i}|{sources[k]['body'].splitlines()[i-1]}" in prompt, 'unseen evidence')
    edits = answer['edits']
    require([(a['file'], a['mode']) for a in edits] == [('record.md', 'set'), ('data.md', 'append')],
            'unhandled edit mode')
    outputs, error = apply_edits(prior, edits)
    receipt, = r['receipts']
    delivered = {name: sha(s) for name, s in outputs.items()}
    require(not error and outputs == steps['draft'] and delivered == receipt['files'] == r['delivered']
            and receipt['accepted'] and not receipt['missing']
            and sum(len(s.encode()) for s in outputs.values()) == q['arms']['G']['deliver_bytes']
            and all((p / 'files' / k).read_bytes() == v.encode()
                    and q['sealed']['G/files/' + k] == delivered[k] for k, v in outputs.items()),
            'output mismatch')

    # The blind review saw exactly these two files. G and H share a single vote.
    b = ARCHIVE / 'judge/B3'
    matched = read(b / 'comparison.json')['T6']['G']
    alias = matched['A']['alias']
    vote = read(b / 'final_blind.json')['A'][alias]
    require(matched['receipt'] == pin(p / 'result.json') == q['sealed']['G/result.json']
            and matched['A'] == dict(alias=alias, **vote)
            and read(b / 'public/A' / f'{alias}.json')['current'] == outputs
            and sorted(read(b / 'map.json')[alias]) == [[6, 'G', 'A'], [6, 'H', 'A']], 'blind key')
    fact = read(p / 'state.json')['table']['AT2024hfs/Swope演化核查']
    require(fact['state'] == 'pending', 'old action state')
    info = dict(receipt=matched['receipt'], delivered=delivered, archived_review=alias,
                shared_by=['G', 'H'], A=vote['pass'], F=vote['F'], historical_state=fact['state'],
                write_key=final['key'], seen=seen, source_count=len(sources),
                archived_tokens=r['spend'], delivered_bytes=q['arms']['G']['deliver_bytes'])
    return {k: v['body'] for k, v in sources.items()}, prior, edits, outputs, info


def failed():
    path = ARCHIVE / 'runs/T2/G'
    result = read(path / 'result.json')
    audit = read(path.parent / 'quality_pass.json')
    receipt, = result['receipts']
    require(pin(path / 'result.json') == audit['sealed']['G/result.json'] and
            result['status'] == 'over_output' and not receipt['accepted'] and
            not result['delivered'] and not receipt['files'] and not list((path / 'files').glob('*.md'))
            and audit['arms']['G']['deliver_bytes'] == 0, 'phantom T2 file')
    return dict(status=result['status'], accepted=receipt['accepted'], delivered=result['delivered'])


def measure(docs, outputs):
    """Independent arithmetic and withdrawal checks on specific archived sentences."""
    def point(k, i, who, jd):
        name, stamp, band, value = [v.strip() for v in docs[k].splitlines()[i-1].strip('|').split('|')]
        require((name, stamp, band) == ('AT2024' + who, jd, 'i'), 'wrong target or filter')
        return [Decimal(x) for x in value.split('+/-')]

    before, sigma0 = point('36328', 15, 'hfs', '2460426.582')
    after, sigma1 = point('36402', 16, 'hfs', '2460428.520')
    old, error = point('36328', 13, 'hfr', '2460426.590')
    with localcontext() as ctx:
        ctx.prec = 28
        delta = f'{after-before:.2f}±{(sigma0**2+sigma1**2).sqrt():.2f}'
    correction = docs['36402'].splitlines()[8]
    line = outputs['record.md'].splitlines()[6]
    require('AT2024hfr on 2460426.590' in correction and 'an artifact' in correction and
            'not detected on that night' in correction and f'i={old}±{error} 是伪影' in line
            and '当夜未检出，未给上限' in line, 'missing retraction')
    require('hfs 两期 i 差 ' + delta + ' mag（假定误差独立）' in line, 'wrong difference')
    return dict(hfs=delta, independent_errors=True, hfr_withdrawal='36402:9',
                points=['36328:13', '36328:15', '36402:16'])


def generated(n, prior, edits, outputs, expected):
    """File-level byte provenance comes from the actual set/append operations."""
    from writer_s import apply_edits

    for name, text in prior.items():
        n.file('T5/' + name, text)
    for index, edit in enumerate(edits):
        key = 'answer.json#edits/' + str(index)
        n.file(key, fmt(edit))
        name = edit['file']
        needed = [key]
        if edit['mode'] == 'append':
            needed.append('T5/' + name)
        actual, error = apply_edits(prior, [edit])
        require(not error and actual[name] == outputs[name], 'single edit mismatch')
        n.file('T6/' + name, actual[name], 'result', groups=[needed],
               seen=['T5/' + k for k in prior])
    hashes = {k: sha(text) for k, text in outputs.items()}
    require(expected == hashes, 'receipt does not cover the generated files')
    n.file('receipt.json#delivered', fmt(expected))
    n.file(COMPUTED, fmt(hashes), 'check',
           groups=[['T6/record.md', 'T6/data.md', 'receipt.json#delivered']])


def capture(n, docs, outputs, seen):
    """Collect automatically discovered citations, then compare to the manual key."""
    for key, text in docs.items():
        n.file(key, text)
    actual = {name: n.capture(name, text, seen=seen) for name, text in outputs.items()}
    verified = {}
    for name, rows in REFERENCES.items():
        require(set(actual[name]) == set(rows), 'changed cited line set')
        for i, refs in rows.items():
            line = outputs[name].splitlines()[i-1]
            expected, anchors = [], {}
            for span in refs.split():
                raw, bounds = span.split(':')
                lo, hi = map(int, bounds.split('–'))
                require(span in line and 1 <= lo <= hi <= len(docs[raw].splitlines()), span)
                expected.append(raw)
                anchors[raw] = [[lo, hi]]
            key = name + '#' + str(i)
            require(sorted(actual[name][i]) == sorted(expected), key + ' capture')
            state = n.state_of(key)
            require(state['current'] and not state['can_authorize']
                    and sorted(state['inputs']) == sorted(expected) and state['anchors'] == anchors,
                    key + ' binding')
            verified[key] = expected
    return verified


def exercise(n, docs, prior, edits, outputs, info):
    generated(n, prior, edits, outputs, info['delivered'])
    refs = capture(n, docs, outputs, info['seen'])
    proof = measure(docs, outputs)
    n.file(CHECK, fmt(proof), 'check', groups=[[POINT]])
    return refs, proof


def without_correction(docs):
    """Remove the actual withdrawal sentence, retaining table rows and all indices."""
    rows = docs['36402'].splitlines(keepends=True)
    first, sep, _ = rows[8].partition('  We note that we have concluded')
    require(sep and first, 'withdrawal scope drift')
    rows[8] = first + '\n'
    return ''.join(rows)


def supplement(n, docs, outputs, seen):
    """A reviewer explicitly supplies the missing source in the isolated branch."""
    line = outputs['data.md'].splitlines()[53]
    require('2460426.590 的 i 点已撤回' in line and '36402' not in line
            and 'not detected' not in docs['36328']
            and measure(docs, outputs)['hfr_withdrawal'] == '36402:9', 'withdrawal evidence')
    anchors = n.state_of(HIDDEN)['anchors']
    require(anchors == {'36328': [[14, 15]]}, 'unexpected old anchors')
    anchors['36402'] = [[9, 9]]
    n.file(HIDDEN, line, 'result', seen=seen, groups=[['36328', '36402']], _lines=anchors)


def cold(n):
    saved = n.checkpoint()
    loaded = Network14.restore(json.loads(json.dumps(saved)))
    require(fp(loaded.checkpoint()) == fp(saved), 'file checkpoint drift')
    return loaded


def current(n, name):
    s = n.state_of(name)
    require(s['can_authorize'] is False, 'file state used as action permission')
    return s['current']


def report():
    docs, prior, edits, outputs, info = replay()
    n = Network14()
    refs, proof = exercise(n, docs, prior, edits, outputs, info)
    n = cold(n)
    require(current(n, CHECK) and current(n, COMPUTED), 'lost proof')
    require('36410' in n.state_of(POINT)['seen'] and '36410' not in refs[POINT], 'co-read loss')
    # Each cited source is removed in isolation. Co-reading alone cannot fail a row.
    for key, sources in refs.items():
        for raw in sources:
            require(not n.intervene(key, removed=[raw]), key + ' missed ' + raw)
        require(n.intervene(key, removed=['36410']), key + ' co-read')
    require(not n.intervene(CHECK, removed=['36328']) and not n.intervene(CHECK, removed=['36402'])
            and n.intervene(CHECK, removed=['36410']), 'check chain')
    require(n.intervene(COMPUTED, removed=['T5/record.md'])
            and not n.intervene(COMPUTED, removed=['T5/data.md']), 'set versus append')
    candidates = sorted([*refs, CHECK, COMPUTED])

    def impact(a):
        require(all(current(a, k) for k in candidates), 'unusable baseline')
        a.file('36402', without_correction(docs))
        a = cold(a)
        return [k for k in candidates if not current(a, k)]

    reverse = n.source_changes(['36402'])
    raw = impact(cold(n))
    require(reverse == sorted(['36402', *raw]) and n.source_changes(['36410']) == ['36410'],
            'wrong source index')
    require(POINT in raw and CHECK in raw and HIDDEN not in raw and COMPUTED not in raw,
            'automatic reference result changed')
    fixed = cold(n)
    supplement(fixed, docs, outputs, info['seen'])
    amended = fixed.state_of(HIDDEN)['anchors']
    adjusted = impact(fixed)
    require(adjusted == sorted([*raw, HIDDEN]), 'reviewed dependency missing')
    require(all(current(n, k) for k in candidates), 'intervention contaminated baseline')
    # The affected file version also covers an unchanged numerical table.
    # A held table row is an extra review, not a newly erroneous measurement.
    stable_rows = docs['36402'].splitlines()[12:16]
    require(stable_rows == without_correction(docs).splitlines()[12:16], 'wrong intervention')
    for row in stable_rows:
        name, stamp, band, value = [v.strip() for v in row.strip('|').split('|')]
        require(name in ('AT2024hfr', 'AT2024hfs') and
                stamp + ' ' + band + '=' + value.replace(' +/- ', '±')
                in outputs['data.md'].splitlines()[52], 'table mismatch')
    require('data.md#53' in raw, 'expected whole-source hold')
    return dict(T2=failed(), T6=info, new_calls=0, new_submissions=0, source_lists=refs,
                explicit_rows=len(refs), explicit_references=sum(map(len, refs.values())),
                co_read_control=dict(source='36410', cited_rows_kept=len(refs)),
                file_inputs={k: sorted(n.state_of(k)['inputs']) for k in
                             ['T6/record.md', 'T6/data.md', COMPUTED, CHECK]},
                numeric_check=proof, removed_sentence='36402:9',
                stale_explicit_only=raw, stale_after_review=adjusted,
                unlinked_withdrawal=HIDDEN, reviewer_supplied_anchors=amended,
                unchanged_table_also_held='data.md#53', can_authorize=False)


if __name__ == '__main__':
    print(report())
