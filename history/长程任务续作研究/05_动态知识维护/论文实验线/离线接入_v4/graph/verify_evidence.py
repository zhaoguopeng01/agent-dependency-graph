"""Read back saved I5 transcripts and independently reopen an offline stage."""
import base64
import gzip
import json
from pathlib import Path
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from graph.test_i5 import GraphAdapter, check_record, compact, no_authority, sha

RESULTS = HERE/'results'
BUNDLE = RESULTS/'stage-one.json.gz'
REPORT = RESULTS/'restart.json'
SOURCE = 'desk/note.md'
DOC = '码头展板\n首班船周五出发。\n'
PRODUCT = 'work/page.md'
QUESTION = '补记展板文字。'
FILES = ('writer.lock', 'research.db', 'audit/1.json',
         'working/evidence/'+SOURCE, 'working/'+PRODUCT)


def seal():
    # First interpreter. Archive only this controlled temporary fixture.
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        root = Path(tmp)
        g = GraphAdapter(root)
        try:
            g.publish(1, {SOURCE:DOC}, QUESTION)
            original = g.read(SOURCE)
            g.write(PRODUCT, original.splitlines()[1] + ' 见 desk/note.md:2。\n')
            g.query('open', path=PRODUCT)  # deliberately no following request
            cp = g.end_stage()
            assert not g.snapshot()['returned'] and len(g.snapshot()['missed']) == 1
        finally:
            g.close()
        data = {'checkpoint':cp, 'sealed_ns':time.time_ns(), 'files':{
            n:base64.b64encode((root/n).read_bytes()).decode('ascii') for n in FILES}}
        BUNDLE.write_bytes(gzip.compress(compact(data).encode('utf-8'),mtime=0))


def restore():
    raw = BUNDLE.read_bytes()
    saved = json.loads(gzip.decompress(raw))
    cp = saved['checkpoint']
    assert set(saved['files']) == set(FILES)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        root = Path(tmp)
        for n in FILES:
            file = root/n
            file.parent.mkdir(parents=True,exist_ok=True)
            with file.open('xb') as out:
                out.write(base64.b64decode(saved['files'][n], validate=True))
        (root/'working'/'evidence'/SOURCE).chmod(0o400)
        first = json.loads((root/'audit/1.json').read_bytes())
        assert check_record(dict(checkpoint=cp,record=first))==3
        g = GraphAdapter.resume(root,cp)
        try:
            before = g.snapshot()
            no_authority(before)
            assert before['drafts'] == first['audit']['drafts']
            assert not before['calls'] and not before['returned']
            new = DOC.replace('周五','周六')
            g.publish(2, {SOURCE:new}, QUESTION)
            nxt = g.query('next')
            assert nxt['base'] is None and nxt['material']=={SOURCE:new}
            assert g.read(PRODUCT) == '首班船周五出发。 见 desk/note.md:2。\n'
            versions = g.query('previous',path=SOURCE)['versions']
            assert [r['text'] for r in versions] == [DOC,new]
            after = g.snapshot()
            no_authority(after)
            assert after['drafts'][PRODUCT]['state']=='changed'
            assert not after['returned'] and not after['edits']
            cp2 = g.end_stage()
            audit = json.loads((root/'audit/2.json').read_bytes())
            assert check_record(dict(checkpoint=cp2, record=audit))==3
            return dict(archive_sha256=sha(raw), initial_tip=cp['tip'],
                        prior_draft_retained=True, pending_read_replayed=False,
                        new_base=nxt['base'], version_texts=[r['text'] for r in versions],
                        native_status=after['drafts'][PRODUCT]['state'],
                        first_steps=3, second_steps=3, approvals=len(after['reviews']))
        finally:
            g.close()


def verify():
    result = json.loads((RESULTS/'I5.json').read_bytes())
    manifest = result['transcript']
    raw = (RESULTS/'local-steps.jsonl.gz').read_bytes()
    assert sha(raw)==manifest['sha256']
    content = gzip.decompress(raw)
    assert sha(content)==manifest['plain_sha256']
    records = [json.loads(s) for s in content.splitlines()]
    assert len(records)==manifest['rows']
    steps = sum(check_record(r) for r in records)
    assert steps == manifest['verified_steps']
    for group, values in result['changes'].items():
        first, second = [r['record']['audit'] for r in records if r['case']==group]
        assert not first['returned'] and not second['returned']
        for name, item in values['rows'].items():
            key = f'work/{name}.md'
            d = first['drafts'][key]
            assert item['links'] == sorted(d['links'])
            assert item['explicit_anchors'] == len(d['anchors'])
            assert item['listing']==second['drafts'][key]['state']
        assert values['automatic_rechecks'] == len(second['rechecks'])
        assert values['changed'] == [k for k,d in values['rows'].items() if d['listing']=='changed']
    actual = restore()
    assert actual == json.loads(REPORT.read_bytes())
    print(compact(dict(stages=len(records), verified_steps=steps, restart=actual)))


if __name__=='__main__':
    assert __debug__
    if sys.argv[1:]==['--seal-stage']:
        seal()
        print('Sealed a local test stage.')
    elif sys.argv[1:]==['--record-restore']:
        evidence = restore()
        REPORT.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(compact(evidence))
    elif not sys.argv[1:]:
        verify()
    else:
        raise SystemExit('Unknown arguments')
