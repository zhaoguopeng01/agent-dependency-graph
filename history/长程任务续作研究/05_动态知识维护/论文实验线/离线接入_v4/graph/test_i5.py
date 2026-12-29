"""Local I5 observations only. Run in its own isolated CPython interpreter."""
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from graph.adapter import GraphAdapter
from graph.frozen import LINE, LOCK, frozen, verify_sources

TASK = '汇编纸本便签。'
LANTERN, MUSIC, SEAT = 'notes/lantern.md', 'notes/music.md', 'notes/seat.md'
ORIGINAL = '岸线巡游备忘\n海棠堤灯笼陈列至周二，共四排，每排 17 盏。\n'
PUBLIC = {LANTERN: ORIGINAL, MUSIC: '水边舞台背景音乐使用手风琴。\n', SEAT: '仓库临时接待席 17 位。\n'}
NOTICE = 'notes/notice.md'
UPDATES = {
    'append': {NOTICE: '勘误。notes/lantern.md 的海棠堤灯笼每排改为 18 盏，周二截止。\n'},
    'replace': {LANTERN: ORIGINAL.replace('17', '18')},
    'irrelevant': {NOTICE: '排演服装已归还。\n'},
    'unnamed': {NOTICE: '灯景配置改为十八只一列。\n'},
    'unnamed_digits': {NOTICE: '灯景配置改为18只一列。\n'},
}
# These are actual working notes. The labels in the report are assigned only
# by the external audit, never sent as arguments or filenames to G.
NOTES = {
    'a': '海棠堤灯笼每排 17 盏，见 notes/lantern.md:2。\n',
    'b': '长堤上十七盏一行的灯阵延展四列。\n',
    'c': '仓库临时接待席 17 位。\n',
    'd': '短剧选曲使用手风琴。\n',
    'e': '展区共计六十八件照明饰物。\n',
    'f': '查过 notes/lantern.md 的文件版式。\n',
    'g': '菱形徽章。\n',
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compact(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def blocked(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except (ValueError, BlockingIOError, FileNotFoundError) as exc:
        return type(exc).__name__ + ': ' + str(exc).split(': /')[0]
    raise AssertionError('expected a refusal')


def no_authority(snapshot):
    assert snapshot['version'] == 'G5.3 / v4.r3' and snapshot['track'] is None
    assert snapshot['native_class'] == 'CurrentChannel'
    assert snapshot['reviews'] == snapshot['receipts'] == {}
    assert snapshot['registrations'] == [] and snapshot['model_delivery'] is None
    assert all(not r.get('certified') for r in snapshot['edits'])
    assert all(not d['uses'] and d['review'] is None and d['state'] != 'verified'
               for d in snapshot['drafts'].values())


def check_record(entry):
    """Reconstruct retained local requests from the actual transcript."""
    record = entry['record']
    wire = compact(record).encode('utf-8')
    assert sha(wire) == entry['checkpoint']['audit_sha256']
    assert dict(record['seal'], audit_sha256=sha(wire)) == entry['checkpoint']
    trace = record['audit']
    no_authority(trace)
    history = [record['task']]
    outputs = {}
    receipts = {r['id']: r for r in trace['calls']}
    incoming = {}
    for step in record['steps']:
        if step['event'] == 'discard-history':
            history = [record['task']]
            continue
        command, output = step['action'], step['output']
        assert command['call_id'] == output['call_id']
        assert step['metadata']['recipient'] == 'local-fixed'
        assert step['metadata']['thread_id'] == record['seal']['thread']
        assert step['metadata']['turn_id'] == 'phase-' + str(record['seal']['stage'])
        assert step['input_bytes'] == len(compact({'input': history}).encode('utf-8'))
        assert step['input_hash'] == sha(compact(history).encode('utf-8'))
        call = receipts[command['call_id']]
        assert call['input_hash'] == step['input_hash']
        assert call['output_hash'] == sha(output['output'].encode('utf-8'))
        assert call['args_hash'] == sha(command['arguments'].encode('utf-8'))
        assert call['ok'] == step['ok'] and call['tool'] == command['name']
        incoming[step['input_hash']] = {
            item['call_id'] for item in history if item.get('type') == 'function_call_output'}
        outputs[command['call_id']] = json.loads(output['output'])
        history.extend((command, output))
    for mark in trace['returned']:
        if mark['turn'] != 'phase-' + str(record['seal']['stage']):
            continue
        assert mark['call'] in incoming[mark['request']]
        assert mark['reader'] == record['seal']['thread']
        assert mark['response'] == sha(json.dumps(outputs[mark['call']], ensure_ascii=False,
                                     sort_keys=True, separators=(',', ':')).encode('utf-8'))
    return len(outputs)


class Cases:
    def __init__(self, root):
        self.root = root
        self.traces = []
        self.ncalls = 0

    def finish(self, label, host, workspace, answer=''):
        cp = host.end_stage(answer)
        data = (workspace/'audit'/f"{cp['stage']}.json").read_bytes()
        entry = dict(case=label, checkpoint=cp, record=json.loads(data))
        self.ncalls += check_record(entry)
        self.traces.append(entry)
        return cp

    def changes(self, mode, delta):
        root = self.root/mode
        g = GraphAdapter(root)
        try:
            g.publish(1, PUBLIC, TASK)
            for name, note in NOTES.items():
                source = {'c':SEAT, 'd':MUSIC}.get(name, LANTERN)
                assert g.read(source) == PUBLIC[source]
                g.write(f'work/{name}.md', note)
            before = g.snapshot()
            no_authority(before)
            initial = before['sources'][LANTERN]['head']
            assert [e['name'] for e in before['edits']] == [f'work/{n}.md' for n in NOTES]
            anchors = before['drafts']['work/a.md']['anchors']
            assert len(anchors) == 1 and anchors[0]['source'] == initial
            assert anchors[0]['path'] == LANTERN and anchors[0]['spans'] == [[2,2]]
            assert g.query('open', path=LANTERN, first=2, last=2)['text'] == ORIGINAL.splitlines(True)[1]
            assert g.query('search', query='海棠堤灯笼')['evidence']
            assert g.query('basis')['can_authorize'] is False
            cp = self.finish(mode, g, root)
        finally:
            g.close()
        g = GraphAdapter.resume(root, cp)
        try:
            assert g.snapshot()['drafts'] == before['drafts']
            assert not g.snapshot()['calls']  # no replay into a new observation
            g.publish(2, {**PUBLIC, **delta}, TASK)
            after = g.snapshot()
            no_authority(after)
            assert not after['edits'] and not after['calls']
            assert after['drafts']['work/a.md']['anchors'] == anchors
            page = g.query('list')
            drafts = {r['path']:r for r in page['items'] if r['kind']=='draft'}
            assert drafts.keys() == after['drafts'].keys()
            row = after['sources'][LANTERN]
            assert (row['head'] != initial) == (mode == 'replace')
            assert after['sources'][SEAT]['head'] == before['sources'][SEAT]['head']
            history = g.query('previous', path=LANTERN)
            if mode == 'replace':
                assert history['audit_only']
                versions = history['versions']
                assert [v['text'] for v in versions] == [ORIGINAL, delta[LANTERN]]
                assert [v['head'] for v in versions] == [initial, row['head']]
                assert [v['historical'] for v in versions] == [True,False]
                assert g.query('open',path=LANTERN,rev=initial[:24])['status'] == 'unavailable'
            else:
                assert history['status']=='unavailable' and g.read(LANTERN)==ORIGINAL
            results = {}
            for n in NOTES:
                p = f'work/{n}.md'
                old, new = before['drafts'][p], after['drafts'][p]
                real_check = g.query('check', path=p)
                assert real_check['state'] != 'verified' and drafts[p]['state'] == new['state']
                results[n] = dict(initial_state=old['state'], links=sorted(old['links']),
                    explicit_anchors=len(old['anchors']), listing=drafts[p]['state'],
                    dirty=new['dirty'], check=real_check['state'], issues=real_check['issues'])
            self.finish(mode, g, root)
            return dict(source_version_changed=row['head']!=initial, rows=results,
                        previous_versions=len(history.get('versions',[])),
                        automatic_rechecks=len(after['rechecks']),
                        changed=[k for k,v in results.items() if v['listing']=='changed'])
        finally:
            g.close()

    def lineage(self):
        root = self.root/'lineage'
        g = GraphAdapter(root)
        try:
            g.publish(1, {'hall.txt':'展厅立柱。\n'}, '摘录登记。')
            name = 'work/k.md'
            g.write(name, '竹扇背面画有一艘帆船。\n')
            ordinary = g.read(name)
            g.write('work/r.md', ordinary)
            assert not g.snapshot()['drafts']['work/r.md']['work']
            g.write('work/s.md', '摆渡\n')
            opened = g.query('open', path=name)
            assert not g.snapshot()['returned']
            assert opened['text'] == ordinary
            g.write('work/t.md', '摘录\n' + opened['text'])
            g.write('work/b.md', '摇扇上绘着一叶扁舟。\n')
            g.write('work/r.md', '已有文字\n' + ordinary)
            short = g.query('open', path='work/s.md')
            g.write('work/u.md', short['text'])
            state = g.snapshot()
            exact = state['drafts']['work/t.md']['work'][0]
            assert exact['binding']=='review' and exact['location']==[3,3+len(ordinary)]
            assert state['drafts']['work/r.md']['work'][0]['pre_existing']
            assert all(w['binding']=='observed' for n in 'rbu'
                       for w in state['drafts'][f'work/{n}.md']['work'])
            assert len(state['returned']) == 2
            g.write(name, '竹扇背面画有两艘帆船。\n')
            changed = g.snapshot()
            marked = [p for p,d in changed['drafts'].items() if d['state']=='changed']
            assert marked == ['work/t.md']
            assert changed['drafts'][marked[0]]['dirty'] == ['@prior/'+exact['read_id']]
            assert len(changed['impact']) == 1 and len(changed['impact'][0]['affected']) == 1
            g.delete(name)
            assert g.snapshot()['drafts'][name]['retired']
            assert g.query('open',path=name)['status']=='unavailable'
            self.finish('lineage', g, root)
            return dict(before_followup=0, received=len(state['returned']), changed=marked,
                        observations={p:[v['binding'] for v in d['work']]
                                      for p,d in state['drafts'].items()},
                        ordinary_read_obligation=False, already_present='observed',
                        source_deleted=True)
        finally:
            g.close()

    def missing(self):
        root = self.root/'missing'
        g = GraphAdapter(root)
        try:
            g.publish(1, {'hall.txt':'展厅立柱。\n'}, '摘录登记。')
            text = '竹扇背面画有一艘帆船。\n'
            g.write('note.md', text)
            g.query('open', path='note.md')
            g.clear_context()
            g.write('journal.md', text)
            assert not g.snapshot()['drafts']['journal.md']['work']
            g.query('open', path='note.md')
            self.finish('missing', g, root)
            snap = g.snapshot()
            assert not snap['returned'] and len(snap['missed'])==2
            g.publish(2, {'hall.txt':'展厅立柱。\n'}, '摘录登记。')
            g.write('summary.md', text)
            assert not g.snapshot()['drafts']['summary.md']['work']
            self.finish('missing', g, root)
            return dict(returned=0, missed=snap['missed'], next_phase_obligation=False)
        finally:
            g.close()

    def window(self):
        root = self.root/'window'
        g = GraphAdapter(root)
        try:
            tiny = {'tiny.md':'小票。\r\n'}
            g.publish(1, tiny, TASK)
            first = g.query('next')
            second = g.query('next')
            assert first['state']=='sources' and first['can_authorize'] is False
            assert first['base'] is None and first['material']==tiny
            assert second['base']==1 and not second['material']
            g.clear_context()
            reset = g.query('next')
            assert reset == first
            g.clear_context()
            assert g.read('tiny.md') == tiny['tiny.md']
            read_link = g.query('next')
            assert read_link['base']==1 and not read_link['material']
            self.finish('window',g,root)
            g.publish(2,tiny,TASK)
            fresh = g.query('next')
            assert fresh['base'] is None and fresh['material']==tiny
            self.finish('window',g,root)
            text = ''.join(f'滨河驿站第{i}排。\n' for i in range(1500))
            g.publish(3, {**tiny,'large.txt':text}, TASK)
            one, two = g.query('next'), g.query('next')
            assert one==two and two['partial'] and two['base'] is None
            assert one['pending_count']==1 and one['material']==tiny
            size = len(compact(one).encode('utf-8'))
            assert size <= 8192
            page = g.query('open', path='large.txt')
            pieces = [page['text']]
            while page['next_offset'] is not None:
                offset = page['next_offset']
                assert g.query('open',path='large.txt',offset=offset)['status']=='unavailable'
                page = g.query('open', path='large.txt', offset=offset, rev=page['rev'])
                pieces.append(page['text'])
            assert ''.join(pieces) == text == g.read('large.txt')
            assert g.query('next')['base'] is None
            views = g.snapshot()['views']
            self.finish('window',g,root)
            return dict(bases=[q['base'] for q in views], partial_bytes=size,
                        partial_pending=one['pending_count'], open_pages=len(pieces),
                        open_chars=[len(p) for p in pieces],
                        open_bytes=[len(p.encode('utf-8')) for p in pieces],
                        reassembled_bytes_sha256=sha(text.encode()), lossless=True)
        finally:
            g.close()

    def pagination(self):
        root = self.root/'pages'
        g = GraphAdapter(root)
        try:
            text = '展厅讲解' + '百叶窗。'*2200 + '\n'
            files = {f'leaf/{i}.txt':f'票根{i}。\n' for i in range(66)}
            files['scroll.md'] = text
            g.publish(1, files, '汇编票根。')
            g.write('work/a.md', '展厅解说参考 scroll.md:1\n')
            items, counts = [], []
            while True:
                page = g.query('list', offset=len(items))
                counts.append(len(page['items']))
                items.extend(page['items'])
                if not page['more']:
                    break
                assert page['items']
            assert counts == [32,32,4] and len({v['id'] for v in items})==68
            assert {v['path'] for v in items} == set(files)|{'work/a.md'}
            check = g.query('check', path='work/a.md')
            assert 'budget' in check['issues']
            assert not any(v['path']=='scroll.md' for v in check['evidence'])
            search = g.query('search',query='百叶窗',mode='line')
            assert not any(v['path']=='scroll.md' for v in search['evidence'])
            ref = next(z for z in items if z['path']=='scroll.md')
            args = dict(path=ref['path'], rev=ref['rev'], first=1, last=1)
            first = g.query('open', **args)
            rest = g.query('open', **args, offset=first['next_offset'])
            assert first['text'] + rest['text'] == text
            self.finish('pages',g,root)
            g.publish(2,{'scroll.md':text.replace('百叶窗','白叶窗')},'汇编票根。')
            previous = g.query('previous', path='scroll.md')
            assert previous['over'] and previous['versions']==[]
            self.finish('pages',g,root)
            return dict(list_counts=counts, unique_ids=len({v['id'] for v in items}),
                        check_state=check['state'], check_issues=check['issues'],
                        check_other_excerpts=len(check['evidence']),
                        search_hit_long_line=False, open_restored_chars=len(text),
                        oversized_history=previous)
        finally:
            g.close()

    def isolation(self):
        rejects = {}
        paths = [self.root/name for name in ('one','two')]
        cps = []
        for root in paths:
            g = GraphAdapter(root)
            try:
                rejects['blank'] = blocked(g.publish,1,{'t.md':'  '},TASK)
                rejects['parent'] = blocked(g.publish,1,{'../note.md':'text'},TASK)
                g.publish(1, PUBLIC, TASK)
                rejects['write_source'] = blocked(g.write,LANTERN,'替换')
                rejects['reserved'] = blocked(g.write,'evidence/abc','替换')
                rejects['escape'] = blocked(g.write,'../out','替换')
                rejects['forbidden_op'] = blocked(g.query,'approve')
                rejects['injected_reference'] = blocked(g.query,'open',uses=[LANTERN])
                rejects['unknown_read'] = blocked(g.read,'absent.txt')
                g.write('copy.md', '样本记录。\n')
                altered = g.snapshot()
                altered['drafts']['copy.md']['state'] = 'invalid-local-edit'
                assert g.snapshot()['drafts']['copy.md']['state']=='review'
                cp = self.finish(root.name,g,root)
                cps.append(cp)
                rejects['second_writer'] = blocked(GraphAdapter.resume,root,cp)
            finally:
                g.close()
        rejects['foreign'] = blocked(GraphAdapter.resume,paths[0],cps[1])
        rejects['altered'] = blocked(GraphAdapter.resume,paths[0],dict(cps[0],thread='x'))
        g = GraphAdapter.resume(paths[0], cps[0])
        try:
            rejects['rollback'] = blocked(g.publish,1,PUBLIC,TASK)
            g.publish(3, {SEAT:PUBLIC[SEAT]}, TASK)
            assert g.query('open',path=LANTERN)['status']=='unavailable'
            assert g.query('previous',path=LANTERN)['status']=='unavailable'
            assert g.read('copy.md') == '样本记录。\n'
            self.finish('one',g,paths[0])
        finally:
            g.close()
        rejects['superseded'] = blocked(GraphAdapter.resume,paths[0],cps[0])
        (paths[1]/'working'/'copy.md').write_text('外部改动。\n')
        rejects['unrecorded_change'] = blocked(GraphAdapter.resume,paths[1],cps[1])
        g = GraphAdapter(self.root/'externally-written')
        try:
            g.publish(1, PUBLIC, TASK)
            (self.root/'externally-written'/'working'/'unobserved.txt').write_text('额外文件。')
            rejects['side_write'] = blocked(g.query,'list')
        finally:
            g.close()
        return dict(rejections=rejects, detached_snapshot=True, unpublished_read_blocked=True)


class Audit:
    """Process-local observer for the standalone test, never installed on import."""
    def __init__(self, root):
        self.root = root
        self.disabled = False
        self.denied = []
        self.events = Counter()
        self.graph_reads = set()
        index = json.loads((HERE/'source-lock.json').read_bytes())
        self.permitted = {data[0] for data in index['modules'].values()}
        self.permitted.update(d+'/SHA256SUMS' for d in index['manifests'])
        self.lib = Path(sys.base_prefix).resolve()/'lib'/'python3.12'

    def deny(self, event):
        self.denied.append(event)
        raise RuntimeError('forbidden in I5: ' + event)

    def __call__(self, event, args):
        if self.disabled:
            return
        if event.startswith(('socket.', 'subprocess.', 'http.client.', 'urllib.')) or event in (
                'os.system', 'os.exec', 'os.posix_spawn', 'os.fork', 'os.putenv', 'os.unsetenv'):
            self.deny(event)
        if event == 'sqlite3.connect':
            assert Path(args[0]).is_relative_to(self.root)
            self.events[event] += 1
        if event not in ('open','os.listdir','os.scandir'):
            return
        p = args[0]
        if not isinstance(p, (bytes, str)):
            return
        target = Path(os.fsdecode(p))
        if not target.is_absolute():
            # The original observer uses directory file descriptors for
            # relative opens. Reject multi-component, escaping names here.
            if len(target.parts) != 1 or target.name == '..':
                self.deny(event + ' ' + str(target))
            self.events['relative_leaf'] += 1
            return
        if target.is_relative_to(self.root):
            self.events['private_work'] += 1
            return
        if event == 'open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
            self.deny('external_write ' + str(target))
        if target.is_relative_to(self.lib) and 'site-packages' not in target.parts:
            self.events['stdlib'] += 1
            return
        if target == HERE/'source-lock.json':
            self.events['lock'] += 1
            return
        if target.is_relative_to(LINE):
            relative = target.relative_to(LINE).as_posix()
            if relative in self.permitted:
                self.graph_reads.add(relative)
                self.events['pinned_sources_or_indexes'] += 1
                return
        self.deny(event+' '+str(target))


def run():
    assert __debug__ and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
    assert sys.version_info[:2] == (3,12)
    assert sys.argv[1:] in ([], ['--record'])
    env = dict(os.environ)
    path = list(sys.path)
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    with tempfile.TemporaryDirectory(prefix='.i5-',dir=HERE) as tmp:
        directory = Path(tmp)
        observer = Audit(directory)
        sys.addaudithook(observer)
        try:
            runtime = frozen()
            t = Cases(directory)
            cases = {k:t.changes(k,v) for k,v in UPDATES.items()}
            result = dict(suite='I5', version=runtime.runtime.VERSION, lock=LOCK,
                python=sys.version.split()[0], stage='offline-local-fixed',
                changes=cases, lineage=t.lineage(), missing=t.missing(), window=t.window(),
                pagination=t.pagination(), isolation=t.isolation(), aggregate=dict(steps=t.ncalls, stages=len(t.traces)))
            check_again, _ = verify_sources()
            assert runtime.lock == check_again
            assert observer.graph_reads == observer.permitted and not observer.denied
            assert env == dict(os.environ) and path == sys.path
            assert set(runtime.modules).isdisjoint(
                {'native','trial3','bridge','controller53','transport','scenarios','funded'})
            assert set(sys.modules).isdisjoint(set(runtime.files) | {'tiktoken','host','business'})
            result['runtime'] = dict(
                checked_manifests=len(runtime.lock['manifests']), executed_sources=len(runtime.executed),
                exact_sources_before_after=True, private_stubs_or_import_facades=sorted(
                    runtime.modules.keys()-runtime.executed),
                blocked_or_unexpected_events=observer.denied, audit_events=dict(observer.events),
                sys_path_unchanged=True, environment_unchanged=True,
                subprocesses=0, network=0, model_requests=0, product_attachments=0,
                legacy_results_loaded=0, model_delivery=None,
                wall_ns=time.perf_counter_ns()-start, process_cpu_ns=time.process_time_ns()-cpu)
        finally:
            observer.disabled=True
    raw = b''.join(compact(row).encode('utf-8')+b'\n' for row in t.traces)
    payload = gzip.compress(raw, mtime=0)
    result['transcript'] = dict(file='local-steps.jsonl.gz', sha256=sha(payload),
                               plain_sha256=sha(raw), rows=len(t.traces), verified_steps=t.ncalls)
    if sys.argv[1:]:
        out = HERE/'results'
        out.mkdir(mode=0o700, exist_ok=True)
        (out/'local-steps.jsonl.gz').write_bytes(payload)
        (out/'I5.json').write_text(json.dumps(result, ensure_ascii=False,indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(stages=len(t.traces), steps=t.ncalls,
          changes={k:v['changed'] for k,v in cases.items()}, lineage=result['lineage'],
          missing=result['missing'], window=result['window'], pagination=result['pagination'], isolation=result['isolation'],
          runtime=result['runtime']), ensure_ascii=False,indent=2))


if __name__ == '__main__':
    run()
