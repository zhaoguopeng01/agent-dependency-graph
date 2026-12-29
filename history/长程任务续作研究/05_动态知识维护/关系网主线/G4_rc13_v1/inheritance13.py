"""Read-only provenance and execution checks. No production state or live transport.

The archive scan is separate from the runtime probes. Imports and old successes
are deliberately excluded from the evidence of execution through Network13.
"""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import importlib.util
import json
import re
import sys

from local13 import *

MAIN = HERE13.parent
PARENT_HASH = 'a16e6b25953dcf55e3bc838f57ce21c900afced83ad9b99d39b784887bf416d1'


def archive():
    """Validate registration through rc12, excluding any rc13 output."""
    anchor = MAIN / '登记快照_v14.json'
    require(pin(anchor) == PARENT_HASH, 'parent snapshot changed')
    manifests, counts = {}, {}
    for number in range(14, 1, -1):
        entry = read(MAIN / f'登记快照_v{number}.json')
        previous = f'登记快照_v{number-1}.json'
        require(entry['上一登记'] == previous and previous in entry['核对'], previous)
        counts[str(number)] = len(entry['核对'])
        for name, digest in entry['核对'].items():
            path = MAIN / name
            require(pin(path) == digest, 'registration drift ' + name)
            if path.name != 'SHA256SUMS' or name in manifests:
                continue
            checked = set()
            for line in path.read_text().splitlines():
                h, item = line.split('  ', 1)
                require(item not in checked and pin(path.parent / item) == h, name + '/' + item)
                checked.add(item)
            manifests[name] = len(checked)
    require(len(manifests) == 14 and sum(manifests.values()) == 2907, 'G4 seals')

    # The original v1 verifier also checks each historical T3 state against
    # the actual Django T2 prefix. The link count may change with documentation.
    spec = importlib.util.spec_from_file_location('g4_v1_registry', MAIN / '核对登记.py')
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    with redirect_stdout(StringIO()):
        old.verify()
    first = read(MAIN / '登记快照_v1.json')
    design = MAIN / 'G4_rc8_设计稿_v1'
    for name, h in read(design / '设计登记.json')['设计文件'].items():
        require(pin(design / name) == h, 'rc8 design ' + name)
    criteria = (MAIN / 'G4_设计稿_v1/04_回归与记录.md').read_text()
    items = re.findall(r'^\| (R\d\d) \|', criteria, re.M)
    require(items == [f'R{i:02}' for i in range(1, 15)], 'regression criteria')
    compat = read(MAIN / 'G4_集成_v1/output/compat.json')
    failures = sum(r['issue'] == 'over_packet' for r in compat['rows'])
    require(compat['n_receipts'] == 8 and failures == 3, 'G3 negative controls')
    brief = pin(MAIN / 'G4_rc8_S240422ed_v1/archive/brief.json')
    require(brief == read(P12 / '版本记录.json')['原任务'], 'task drift')
    return dict(registry=PARENT_HASH, original_task=brief, archived_only=True,
                prior_manifests=len(first['历史封存清单']), prior_records=first['历史封存条数'],
                registration_entries=counts, G4_manifests=manifests,
                G4_records=sum(manifests.values()), G3_saved_packet_failures=failures,
                design_checks=items)


@contextmanager
def capture():
    """Collect executed functions in old versions during the enclosed probes only."""
    seen = set()
    prefix = str(MAIN) + '/'
    prior = sys.getprofile()

    def record(frame, event, arg):
        if event != 'call':
            return
        code = frame.f_code
        if code.co_filename.startswith(prefix):
            seen.add((code.co_filename[len(prefix):], code.co_qualname))

    sys.setprofile(record)
    try:
        yield seen
    finally:
        sys.setprofile(prior)


def screen_fixture(g):
    """Test-only external finding for the initial, fully specified scenario."""
    f = g.frontier()
    require(f['sources'], 'fresh sources must be screened')
    g.screen_changes(f['ticket'], {sid: {} for sid in f['sources']},
                     reviewer='fixture', reason='controlled initial facts, no additional restrictions')


def approve(g, k, purpose='check', **options):
    req = g.request_use(k, purpose)
    return g.review_use(req, actor='fixture', reason='synthetic pre-agreed use',
                        decision='yes', cited=req['pins'], **options)


def synthetic():
    """Observe paths for aliases, authority, exact lines, text, and use review."""
    from network13 import Network13
    from network11 import candidate_receipt
    from test_graph9 import doc, row
    from retrieval_s import Desk
    src = dict(doc('10001'), title='observations',
               body='# Scope\nX446 observed\nX446 only in the eastern area')
    other = doc('10002')
    documents = [src, other, dict(src, id='copy', origin='10001')]
    desk = Desk(1, documents, [d['id'] for d in documents], '01', {}, 'review X446')
    claims = [dict(id=k, rank=1, scope='experiment', decision='b', **{'from': '01'})
              for k in ('10001', '10002')]
    rows = dict(a=row('a', scope='X446', source='copy', pins={'copy': [2]}),
                b=row('b', source='10002', pins={'10001': [2], '10002': [1]},
                      authority=dict(claims=claims, groups=[['10001', '10002']])))
    draft = [('a', '记录。', True), ('b', '依据a执行。', True)]
    e = dict(src='a', dst='b', kind='支撑', basis='引用')
    single = candidate_receipt(draft, [e], 'one')
    conflict = candidate_receipt(draft, [dict(e, kind='范围')], 'two')
    with capture() as calls:
        n = Network13()
        n.g.advance(desk.epoch, documents, rows, {'b': [['a']]})
        require(not n.g.resolve('a', 'check')['can_authorize'], 'unscreened')
        screen_fixture(n.g)
        require(n.g.bank.alias == {'copy': '10001'}, 'alias mismatch')
        require(n.g.table['b']['state'] == 'valid', 'independent authority')
        n.observe_raw('sample', '01', '甲：原件。\n乙：依据甲执行。', epoch=1)
        bindings = {'a': 'a', 'b': 'b'}
        n.extract('work', '01', draft, [single], bindings=bindings)
        n.extract('work', '01', draft, [single, conflict], threshold=2, bindings=bindings)
        disputes = n.discrepancy_read('work')['items']
        require({x['kind'] for x in disputes} == {'drift', 'panel'}, 'missing dispute')
        require(not any(x['can_authorize'] for x in disputes), 'dispute authorized')
        impact, = n.impacts(['a'])
        require(impact['tier'] == 'priority' and not impact['can_authorize'], 'priority')
        require(not n.g.resolve('b', 'check')['can_authorize'], 'candidate promoted')
        require(approve(n.g, 'a')['can_authorize'], 'cannot review leaf')
        require(approve(n.g, 'b')['can_authorize'], 'cannot review composite')
        state = n.checkpoint()
        cold = Network13.restore(json.loads(json.dumps(state)))
        require(fp(cold.checkpoint()) == fp(state), 'network restore')
        require(cold.reader.g is cold.g, 'stale reader')
        result = cold.query(desk, ['b'], 'check')
        require(result['usable'] == ['b'] and result['shown']['10001'] == [1, 2, 3],
                'same-source qualifier or proof missing')
        require(not cold.query(desk, ['b'], 'check', result['tokens'] - 1)['usable'],
                'partial proof returned')
        require(not cold.query(desk, ['b'], 'other')['usable'], 'purpose leak')
        require(not cold.query(desk, ['b'], 'check', scopes={'a': 'other'})['usable'],
                'ancestor scope leak')
        cold.g.challenge('a', 'authority needs confirmation', reviewer='fixture')
        after_challenge = cold.query(desk, ['b'], 'check')['usable']
        require(not after_challenge, 'stale approval after challenge')
    # Pin actual functions to their defining file. Imports, mocks or a second
    # class with an identical method name cannot satisfy the check by name alone.
    expected = {
        'G4_集成_v1/core.py': ['Network.commit'],
        'G4_rc4_v1/relation4.py': ['units'],
        'G4_rc5_v1/directed5.py': ['fuse'],
        'G4_rc6_v1/represent6.py': ['atoms'],
        'G4_rc6_v1/relations6.py': ['links'],
        'G4_rc7_v1/impact7.py': ['use'],
        'G4_rc8_v1/maintain8.py': ['Archive.receive', 'assess'],
        'G4_rc9_v1/graph9.py': ['Graph9.advance', 'Graph9._ground'],
        'G4_rc10_v1/guard10.py': ['Guard10._advance'],
        'G4_rc10_v1/graph10.py': ['Network10.observe'],
        'G4_rc10_v1/lookup10.py': ['Evidence10.query'],
        'G4_rc11_v1/network11.py': ['merge', 'verify_material'],
        'G4_rc12_v1/text12.py': ['Text12.extract', 'Text12.impacts'],
        'G4_rc12_v1/gate12.py': ['UseGraph._advance', 'UseGraph.review_use'],
        'G4_rc12_v1/network12.py': ['Evidence12._proof'],
    }
    missing = [(path, name) for path, functions in expected.items()
               for name in functions if (path, name) not in calls]
    require(not missing, 'missing runtime calls ' + repr(missing))
    return dict(observed=expected, verified_functions=sum(map(len, expected.values())),
                aliases=cold.g.bank.alias, disputes=sorted(d['kind'] for d in disputes),
                lines=result['shown'], after_challenge=after_challenge)


def historical():
    """Read old snapshots, keeping T2 and T6 independent. No inferred coverage."""
    from network13 import Network13
    from checklayout11 import fixture, answers
    from audit_layout12 import edited
    from selective12 import rebuild_visible
    references = read(P12 / 'integrated_result.json')['joint']
    layouts = read(P11 / 'layouts.lock.json')['evidence']
    output = {}
    for t in (2, 6):
        old, z = fixture(t)
        before = old.g.snapshot()
        n = Network13(old.g, old.d)
        s = n.prepare(z, 3)
        pages = answers(t)
        require(s.identity == layouts[str(t)]['directory']['sha'], 'default layout changed')
        for mode, ref in layouts[str(t)].items():
            require(n.prepare(z, 3, mode=mode).identity == ref['sha'], 'control changed ' + mode)
        cold = n.review_read(s, pages)
        require(not cold['can_authorize'] and cold['held'], 'unreviewed proposal')
        cache = n.retain(s, pages, cold, reader='a', generation=1)
        modified = edited(pages, [cold['held'][0]])
        patch = n.update_visible(s, modified, cache, reader='a', generation=1, visible=cold)
        require(patch['mode'] == 'patch' and
                rebuild_visible(cold, patch['text'], z.words) == n.review_read(s, modified)['text'],
                'retained material drift')
        require(n.update_visible(s, modified, cache, reader='b', generation=1, visible=cold)['mode'] == 'full',
                'wrong reader')
        require(n.reread(s, pages, cold['held']) == cold, 'incomplete joint review')
        n.commit_pending(s, pages)
        state = n.checkpoint()
        restored = Network13.restore(state)
        require(fp(restored.checkpoint()) == fp(state) and before == old.g.snapshot(), 'state changed')
        g = restored.g
        check = dict(held=len(cold['held']), cold=cold['tokens'],
                     pending_scope=len(g.frontier()['sources']),
                     reviewed_actions=sum(bool(g.resolve(k, 'use')['can_authorize']) for k in g.table))
        for k, v in check.items():
            require(v == references[str(t)][k], f'T{t} {k} mismatch')
        output[str(t)] = dict(**check, modes=sorted(layouts[str(t)]), reconstructed=True)
    return output


def planner():
    """Reuse the rc12 synthetic sequence and an independently computed full solution.

    Input includes trusted synthetic judgments. Here the extra scope operations
    replace the rc12 assumption of known effects. They are counted separately.
    """
    from network13 import Network13
    import oracle12 as o
    n = Network13()
    decisions = dict.fromkeys(o.NAMES, 'yes')
    reference = o.Ledger()
    records, global_reads, scope_reads = [], 0, 0
    for t, event, key, vote in o.EVENTS:
        g = n.g
        reference.tick(t, event, key)
        if event == 'initial':
            delta = o.start(g)
            screen_fixture(g)
            global_reads += 1
        else:
            docs = [o.doc('incoming'+t, t)] if event == 'arrival' else []
            rows = {key: o.row(key, 'revoked', source='base', use='act '+key)} if event == 'revoke_fact' else {}
            delta = g.advance(t, docs, rows, {})
        seeds = set(delta['changed'])
        if event == 'arrival':
            require(not g.plan_checks(o.TASK, seeds)['check'], 'unscreened source')
            sid = 'incoming' + t
            seeds.update(g.bound_sources(g.frontier()['ticket'], {sid: [key] if key else []},
                                         reviewer='fixture', reason='predefined direct scope'))
            global_reads += 1
            if key:
                seeds.update(g.settle_scope(g.scope_read(key, sid), verdict='use', lines=[2],
                                            reviewer='fixture', reason='predefined use change'))
                scope_reads += 1
        if event == 'challenge':
            seeds.update(g.challenge(key, 'new interpretation', reviewer='fixture'))
        if vote:
            decisions[key] = vote
        reference.target(event, key, vote)
        asked = []
        while True:
            batch = g.plan_checks(o.TASK, seeds)['check']
            if not batch:
                break
            require(not set(asked).intersection(batch), 'repeated review')
            for k in batch:
                o.submit(g, k, decisions[k], t)
                asked.append(k)
        n = Network13.restore(n.checkpoint())
        verified = o.compare(n.g, reference, fresh=True)
        records.append(dict(t=t, requests=asked, queries=verified['queries'], valid=verified['valid']))
    parent = read(P12 / 'integrated_result.json')['planner']
    require(len(records) == len(parent['steps']) and
            all(rec['requests'] == prior['requests'] and rec['valid'] == prior['valid']
                for rec, prior in zip(records, parent['steps'])), 'planner drift')
    return dict(queries=sum(x['queries'] for x in records), uses=sum(len(x['requests']) for x in records),
                scope_batches_including_initial=global_reads, scope_items=scope_reads, steps=records)


def report():
    return dict(archive=archive(), new_entry=synthetic(), migration=historical(), planner=planner())


if __name__ == '__main__':
    print(json.dumps(report(), ensure_ascii=False, indent=2))
