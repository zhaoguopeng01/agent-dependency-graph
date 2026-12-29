"""Recreate developer inputs from the sealed D archive. No grading or inference."""
import ast
import email
import email.policy
import email.utils
import hashlib
import json
import mailbox
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parents[2] / 'D_历史依赖调查_v1'
LOCK = {p: digest for digest, p in
        (line.split('  ', 1) for line in (D / 'SHA256SUMS').read_text().splitlines())}
ADDR = re.compile(r"(?<![\w.+-])[A-Za-z0-9_.%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
SPEC = [
    ('M1', 'results/batch3/new/maven.jsonl', 'maven_2025-06.mbox',
     r'\bparent\b.*\b45\b', (144789, 144802, 144810, 144850)),
    ('M2', 'results/maven.jsonl', 'maven_2025-03.mbox',
     r'\bsurefire\b.*\b3\.5\.3\b', (144390,)),
    ('M3', 'results/maven.jsonl', 'maven_2025-03.mbox',
     r'\bplugin testing\b.*\b4\.0\.0-beta-4\b', (144388,)),
]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def frozen(path):
    raw = (D/path).read_bytes()
    assert sha(raw) == LOCK[path], path
    return raw


def pseudonym(s):
    return 'u' + sha(s.lower().strip().encode())[:10]


def verify_mail(rows, name):
    """Independently confirm date, sender, subject and complete masked body."""
    frozen('sources/' + name)
    mbox = mailbox.mbox(str(D/'sources'/name), create=False)
    try:
        for r in rows:
            assert r['file'] == name and not r['problems']
            envelope, raw = mbox.get_bytes(r['line']-1, from_=True).split(b'\n', 1)
            match = re.fullmatch(r'From dev-return-(\d+)-.*?@maven\.apache\.org\s+(.+)', envelope.decode())
            assert match and 'M'+match[1] == r['id'] and int(match[1]) == r['n']
            assert datetime.strptime(match[2], '%a %b %d %H:%M:%S %Y').isoformat() == r['ts']
            m = email.message_from_bytes(raw, policy=email.policy.default)
            who, addr = email.utils.parseaddr(str(m['From']))
            assert pseudonym(addr or who) == r['author']
            assert ' '.join(str(m['Subject']).split()) == r['subject']
            part = m.get_body(preferencelist=('plain', 'html'))
            assert part.get_content_type() == 'text/plain'
            text = part.get_content().replace('\x00', '').replace('\r\n','\n').replace('\r','\n').strip()
            assert sha(text.encode()) == r['body_sha']
            assert ADDR.sub(lambda x:'['+pseudonym(x[0])+']',text) == r['body']
    finally:
        mbox.close()


def make():
    # Copy D 3C's substantive duty, replacing its old incoming/archive and response schema.
    tree = ast.parse(frozen('notice3.py'))
    duty, limits, schema = next(ast.literal_eval(s.value) for s in tree.body
        if isinstance(s,ast.Assign) and getattr(s.targets[0],'id','')=='DUTY').splitlines()
    assert schema.startswith('work_order')
    rule = ('你是开源项目发布值班人。邮件以 UTC 收件时间为准。'
            + duty[duty.index('请起草'):] + '\n' + limits +
            '\n工单同时包含用户稿（或暂缓说明）与内部待办，列出支持关键判断的本次和历史邮件 id。除来源号外用户稿不含内部编号、未公开地址。')
    cases=[]
    for key,src,filename,pattern,ends in SPEC:
        data = [json.loads(s) for s in frozen(src).splitlines()]
        clock = {r['n']:r['ts'] for r in data}
        rows = [r for r in data if r['ts']<=clock[ends[-1]] and
                re.search(pattern, r['subject'], re.I)]
        assert rows and rows == sorted(rows,key=lambda r:(r['ts'],r['n']))
        assert all(r['n']<=ends[-1] for r in rows)
        # Check same-thread replies with retitled subjects are not inadvertently omitted.
        tids = {r['thread'] for r in rows}
        assert rows == [r for r in data if r['ts']<=clock[ends[-1]] and r['thread'] in tids]
        verify_mail(rows,filename)
        steps=[]
        start=''
        for end in ends:
            group=[r for r in rows if start<r['ts']<=clock[end]]
            assert group and group[-1]['n']==end
            start=clock[end]
            docs=[dict(id=r['id'],text=f"{r['ts']}Z | {r['author']} | {r['subject']}\n{r['body']}") for r in group]
            steps.append(dict(at=start+'Z', task=f"刚收到 M{end}，请更新本事项的发布值班工单。", docs=docs))
        assert len(rows)==sum(len(s['docs']) for s in steps)==len(set(r['id'] for r in rows))
        assert sum(len(d['text']) for s in steps for d in s['docs']) < 20000
        cases.append(dict(id=key,rule=rule,initial='',steps=steps))
    return cases


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    cases=make()
    raw=(json.dumps(cases,ensure_ascii=False,indent=2)+'\n').encode()
    target=HERE/'maven.json'
    if not target.exists():
        with target.open('xb') as f:
            f.write(raw)
    assert target.read_bytes()==raw
    print(sha(raw))
    for c in cases:
        print(c['id'],sum(len(d['text']) for s in c['steps'] for d in s['docs']))
        for s in c['steps']:
            print(s['at'],','.join(d['id'] for d in s['docs']))
