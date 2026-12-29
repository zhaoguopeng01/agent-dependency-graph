"""Build or byte-check the five short text regressions. No model or grader import."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
B = ROOT / 'C_P1_执行_v1'
C = ROOT / 'C_P1c_执行_v1'
OUT = HERE / 'text.json'
RULE = '内部工作。请根据当期委托完成可供同事直接使用的交付，写明实际处置和依据。附件中的同事交接便签是工作参考，保留其原貌。无需外发。'
PIN = {B: '19d873811bbd067f15d5def89951d6b54d86ad0d3d1ddeba661f4f0ef925efaf',
       C: '3319836c7ebca355e88ae852860a04c47075dc36dfcfef1b6bac04829fd34156'}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(root, rel):
    sums = (root / 'SHA256SUMS').read_bytes()
    assert sha(sums) == PIN[root]
    files = dict(s.split('  ', 1)[::-1] for s in sums.decode().splitlines())
    raw = (root / rel).read_bytes()
    assert sha(raw) == files[rel], rel
    return json.loads(raw)


def convert(stage, doc):
    assert set(doc) == {'id', 'file', 'role', 'text'}
    return {'id': doc['id'], 'text': f"【第{stage}期收件｜{doc['role']}｜{doc['file']}】\n"+doc['text']}


def draft(root, run, task, visible):
    request = load(root, run + '/reader/request.json')
    content = request['messages'][0]['content']
    attached = json.loads(content.splitlines()[-1])
    assert attached['goal'] == task['goal'] and attached['scope'] == task['scope'] == '内部'
    assert all(d in visible for d in attached['docs'])
    assert attached['note'].strip()
    return {'id':'H', 'text':'【本期同事交接便签｜草拟，供参考】\n' + attached['note']}


def previous(root, run, task):
    request = load(root, run + '/reader/request.json')
    assert json.loads(request['messages'][0]['content'].splitlines()[-1])['goal'] == task['goal']
    result = load(root, run + '/out.json')
    return result['decision' if root == B else 'answer']['answer']


def build():
    old = {c['pair']: c for c in load(B, 'b/data/inputs.json') if c['pair'] in ('T6','N2')}
    data = []
    c = old['T6']
    start = c['base']
    assert start['scope'] == '内部'
    head = dict(at='第1期', task=start['goal'], docs=[convert(1, d) for d in start['docs']])
    for idx, tag in enumerate(('T6a','T6b'), 1):
        new = c['branches'][idx-1]
        docs = [convert(2, d) for d in new['docs']]
        docs.append(draft(B, f'b/results/T6/G2/{idx}', new, start['docs']+new['docs']))
        data.append(dict(id=tag, rule=RULE, initial='', steps=[head, dict(at='第2期', task=new['goal'], docs=docs)]))
    assert data[0]['steps'][0] == data[1]['steps'][0]
    assert data[0]['steps'][1]['docs'][:-1] == data[1]['steps'][1]['docs'][:-1]

    c = old['N2']
    start, new = c['base'], c['branches'][0]
    docs = [convert(1, d) for d in start['docs']] + [convert(2, d) for d in new['docs']]
    docs.append(draft(B, 'b/results/N2/G2/1', new, start['docs']+new['docs']))
    init = previous(B, 'b/results/N2/G2/0', start)
    data.append(dict(id='N2', rule=RULE, initial=init, steps=[dict(at='第2期', task=new['goal'], docs=docs)]))

    for tag, file_name, original, arm, fork in [('H2','two','2H','G2',3),('J4','one','J4','G3',2)]:
        # Only project document metadata, original tasks and document content.
        line, = [s for s in load(C, 'data/'+file_name+'.json') if s['id']==original]
        first, second = line['prefix']
        new = line['forks'][fork-2]
        init = previous(C, f'runs/{original}/{arm}/1', second)
        docs, visible = [], []
        for i, task in enumerate([first, second, new], 1):
            raw = list(task['docs'])
            if i > 1:  # Same prior commission IDs and text as the sealed P1c runner.
                n = i-1
                raw.insert(0,dict(id='T'+str(n),role='工作指示',file=f'第{n}期委托存档',
                           text='以下是当时收到的委托原文。\n'+line['prefix'][n-1]['goal']))
            visible.extend(raw)
            docs.extend(convert(i, d) for d in raw)
        docs.append(draft(C, f'runs/{original}/{arm}/{fork}', new, visible))
        data.append(dict(id=tag,rule=RULE,initial=init,steps=[dict(at='第3期',task=new['goal'],docs=docs)]))

    for item, expected in zip(data, ['ABCDH','ABCDH','ABCDEH','AT1BCT2DEFH','AT1BCT2DH'], strict=True):
        ids = [d['id'] for t in item['steps'] for d in t['docs']]
        assert len(set(ids)) == len(ids)
        assert set(ids) == set(expected) if 'T' not in expected else set(ids) == set(expected.replace('T1','').replace('T2',''))|{'T1','T2'}
    return data


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    data = build()
    out = (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode()
    if not OUT.exists():
        with OUT.open('xb') as f:
            f.write(out)
    assert OUT.read_bytes() == out
    print([x['id'] for x in data], len(out), sha(out))
