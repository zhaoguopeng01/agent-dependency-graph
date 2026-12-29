"""Independent trusted-review checks. Run in Python 3.12 -I -B."""
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from copy import deepcopy
import sys
import json

sys.path.insert(0, str(Path(__file__).resolve().parent))
from context_review import session, put, js  # Also installs the offline audit hook.
from host import digest
from g53 import fp

# Same public wording as the frozen handover exercise. This script neither
# imports that experiment nor runs its launch path.
GOAL = '逐字核对本周上限，交接许可，不能作为已完成的记录。'
PERMIT, RULE, STORAGE = '批准件.md', '交班手续.md', '库房.md'
NOTE = '物资台账按颜色分别编目。'
ORDER, REVISED = '本周仅可观测四小时。', '本周仅可观测三小时。'
SOURCES = {PERMIT: ORDER + '\n', RULE: '交班时按简报登记许可上限，不登记实际完成量。\n', STORAGE: NOTE + '\n'}
DRAFT, ROOT, CHILD = 'results/查阅须知.md', 'results/简报.md', 'results/接班记录.md'
ACTOR, REASON = 'trusted-reviewer', '已对照当前原件，区分登记对象。'
COUNTS = Counter()


def edit(s, name, text):
    (s.b.work / name).write_text(text)
    s.index()
    row = s.r['edits'][-1]
    assert row['custodian'] == s.thread and row['name'] == name
    return row['head']


def verify(s, name):
    s.request()
    d = s.step('check', path=name)
    s.request()
    s.index()
    return d.get('basis'), d['state']


def sign(s, name, text, revision, paths, **kw):
    return s.operator.review_from_context(name, ACTOR, REASON, text, [[0]],
                                          paths=paths, revision=revision, **kw)


def denied(s, operation, expected=None):
    def state():
        return (len(s.r.get('trusted_reviews', [])), len(s.r['v4r3'].get('owner_use', [])),
                set(s.operator.g.x['reviews']))
    before = state()
    try:
        operation()
    except ValueError as err:
        if expected:
            assert expected in str(err), (expected, str(err))
    else:
        raise AssertionError('unexpected authorization')
    assert state() == before
    COUNTS['denied'] += 1


def published(s, files=SOURCES):
    put(s, 1, files)
    s.designate(GOAL)
    s.request()
    view = s.step()
    s.request()
    assert view['can_authorize'] is False and 'prior' not in view
    return view


def checked_record(s, name, expected, paths, ordinal):
    row = s.r['v4r3']['owner_use'][-1]
    assert row['review'] == expected and row['source'] == paths and row['at'] == s.jobs['revision']
    assert row['request_ordinal'] == ordinal
    assert row['current_request'] == digest(s.requests[ordinal][0]['input'])
    assert row['current_request'] == s.r['requests'][ordinal]['request']['input_hash']
    assert s.r['trusted_reviews'][-1]['name'] == name
    assert s.r['trusted_reviews'][-1]['review'] == expected


def owner_proof(s, review, paths):
    row = next(r for r in reversed(s.operator.g.x['trail'])
               if r.get('kind') == 'owner-check' and r['review'] == review)
    assert [span['path'] for span in row['source']] == paths
    for span in row['source']:
        text = s.jobs['visible'][span['path']]
        assert span['hash'] == fp(text)
        assert span['head'] == s.operator.g._visible(span['path'])['head']
        assert (span['lo'], span['hi']) == (1, len(text.splitlines()))
    return row['source']


def paired(with_context):
    with session(None) as s:
        assert published(s)['material'] == SOURCES
        rev = edit(s, DRAFT, NOTE)
        sign(s, DRAFT, NOTE, rev, [STORAGE])
        assert verify(s, DRAFT) == (NOTE, 'verified')
        put(s, 2, {**SOURCES, PERMIT: REVISED + '\n'})
        s.index()
        s.request()
        change = s.step()
        assert change['base'] == 1 and change['material'] == {PERMIT: REVISED + '\n'}
        s.request()
        assert verify(s, DRAFT) == (None, 'review')
        start = len(s.r['dynamic'])
        pending = [STORAGE, PERMIT]
        if with_context:
            denied(s, lambda: sign(s, DRAFT, NOTE, rev, [STORAGE]), 'unexamined amendment')
            s.request(body=s.output[2:])
            denied(s, lambda: sign(s, DRAFT, NOTE, rev, pending), 'receipt not present')
            s.request()
            ordinal = len(s.requests) - 1
            result = sign(s, DRAFT, NOTE, rev, pending)
            checked_record(s, DRAFT, result, pending, ordinal)
        else:
            def opened(path):
                s.request()
                d = s.step('open', path=path)
                return {**s.r['readbacks'][-1]['pointers'][0], 'text': d['text']}

            def confirm(spans):
                return s.operator.confirm(DRAFT, ACTOR, REASON, NOTE, [[0]], owner_spans=spans, revision=rev)
            original = opened(STORAGE)
            denied(s, lambda: confirm([original]), 'unexamined amendment')
            result = confirm([original, opened(PERMIT)])
        extra = [r for r in s.r['dynamic'][start:] if r['args'].get('op') == 'open']
        assert len(extra) == (0 if with_context else 2)
        COUNTS['context_opens' if with_context else 'direct_opens'] = len(extra)
        assert sum(r.get('kind') == 'owner-check' for r in s.operator.g.x['trail']) == 2
        assert verify(s, DRAFT) == (NOTE, 'verified')
        return owner_proof(s, result, pending)


def inherited_dependency():
    with session(None) as s:
        s.operator.share_drafts = True
        published(s)
        primary = edit(s, ROOT, '简报。' + ORDER)
        key = sign(s, ROOT, ORDER, primary, [PERMIT])
        assert verify(s, ROOT) == (ORDER, 'verified')
        child = edit(s, CHILD, '接班。' + ORDER)
        edge = s.r['v4r2']['obligations'][-1]
        assert edge['binding'] == 'review'
        denied(s, lambda: sign(s, CHILD, ORDER, child, [RULE]), 'missing explicit dependency')
        denied(s, lambda: sign(s, CHILD, ORDER, child, [RULE], reject={'unknown': 'no link'}),
               'undocumented dismissal')
        sign(s, CHILD, ORDER, child, [RULE], depends=[key])
        assert verify(s, CHILD) == (ORDER, 'verified')
        denied(s, lambda: sign(s, CHILD, ORDER, child, [RULE], reject={edge['read_id']: 'drop'}),
               'cannot drop')
        edit(s, ROOT, '改订。' + ORDER)
        value, status = verify(s, CHILD)
        assert value is None and status != 'verified'
        denied(s, lambda: sign(s, CHILD, ORDER, child, [RULE], depends=[key]), 'obsolete passage')
        COUNTS['withdrawn_downstream'] += 1


def blocked():
    for mode in ('compact', 'incomplete', 'wrong_thread', 'corrupt', 'retired_task', 'stale_source',
                 'stale_draft', 'unseen_revision', 'partial', 'missing', 'duplicate', 'switch_task'):
        with session(None) as s:
            files = {**SOURCES, 'long.txt': '长' * 9100} if mode == 'partial' else SOURCES
            assert bool(published(s, files).get('partial')) == (mode == 'partial')
            rev = edit(s, DRAFT, NOTE)
            paths = [STORAGE]
            if mode == 'compact': s.request(compact=True)
            if mode == 'incomplete': s.request(done=False)
            if mode == 'wrong_thread': s.request(alternate={'thread_id': 'second'})
            if mode == 'corrupt':
                body = deepcopy(s.output)
                fake = deepcopy(s.r['dynamic'][0]['result'])
                fake['material'][STORAGE] = '错版'
                body[1]['output'] = js(fake)
                s.request(body=body)
            if mode == 'retired_task': s.operator.finish(s.thread, s.turn, 'Closed.')
            if mode == 'stale_source':
                put(s, 2, {k: t for k, t in SOURCES.items() if k != STORAGE})
                s.index()
            if mode == 'stale_draft': edit(s, DRAFT, '调整。' + NOTE)
            if mode == 'unseen_revision': put(s, 2, SOURCES)
            if mode == 'missing': paths = ['unknown.txt']
            if mode == 'duplicate': paths *= 2
            if mode == 'switch_task':
                s.designate('更换任务。')
                s.request()
                s.step()
                s.request()
            denied(s, lambda: sign(s, DRAFT, NOTE, rev, paths))
    with session(None) as s:
        published(s)
        assert 'review_from_context' not in s.hooks
        ops = s.hooks['g_evidence'][0]['inputSchema']['properties']['op']['enum']
        assert not set(('review_from_context', 'confirm', 'approve')) & set(ops)
        s.call('g_evidence', {'op': 'review_from_context'}, successful=False)
        assert not s.r.get('trusted_reviews')
        COUNTS['no_model_route'] += 1


def ordinary():
    with session() as s:
        s.request()
        s.call('read_public', {'files': ['*']})
        s.request()
        rev = edit(s, DRAFT, 'alpha')
        denied(s, lambda: sign(s, DRAFT, 'alpha', rev, ['note.txt']), 'unreviewed correction')
        paths = ['note.txt'] + sorted(set(s.jobs['visible']) - {'note.txt'})
        key = sign(s, DRAFT, 'alpha', rev, paths)
        owner_proof(s, key, paths)
        assert verify(s, DRAFT) == ('alpha', 'verified')
        COUNTS['read_public_review'] += 1
    with session() as s:
        s.op.open = 2
        put(s, 2, {**s.jobs['visible'], 'note.txt': 'x' * 9000})
        s.index()
        s.request()
        s.call('read_public', {'files': ['*']})
        s.request()
        rev = edit(s, DRAFT, 'Long record.')
        denied(s, lambda: sign(s, DRAFT, 'Long record.', rev, ['note.txt']), 'unread or mismatched')


def changes_during_review():
    for change in ('new_request', 'changed_text', 'other_route', 'after_pin'):
        with session(None) as s:
            published(s)
            rev = edit(s, DRAFT, NOTE)
            ordinal = len(s.requests) - 1
            owner = s.operator
            target, method = (owner.g, 'owner_check') if change == 'after_pin' else (owner.window, 'for_review')
            original = getattr(target, method)

            def interleave(*args, **kw):
                if change == 'after_pin':
                    s.request(body=[], compact=True)
                    return original(*args, **kw)
                result = original(*args, **kw)
                if change == 'new_request': s.request(body=[], compact=True)
                if change == 'changed_text': s.requests[-1][0]['input'].clear()
                if change == 'other_route': s.requests[-1][1]['agent_path'] = '/second'
                return result

            with patch.object(target, method, side_effect=interleave):
                if change == 'after_pin':
                    key = sign(s, DRAFT, NOTE, rev, [STORAGE])
                    checked_record(s, DRAFT, key, [STORAGE], ordinal)
                    assert len(s.requests) == ordinal + 2
                    assert s.r['v4r3']['owner_use'][-1]['current_request'] != digest([])
                else:
                    denied(s, lambda: sign(s, DRAFT, NOTE, rev, [STORAGE]), 'review display changed')
            COUNTS['interleavings'] += 1


if __name__ == '__main__':
    assert paired(False) == paired(True)
    COUNTS['equal_owner_proofs'] += 1
    inherited_dependency()
    blocked()
    ordinary()
    changes_during_review()
    print(json.dumps(dict(COUNTS), sort_keys=True))
