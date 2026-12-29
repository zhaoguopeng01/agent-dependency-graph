"""Export the original G0 reader-visible sources, with no old verdicts or graph."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2] / 'C_信息关系网_最小验证_v1'
SEAL = '670c2193ddcabcd8d225a46ea507d59d6e2be1a32caa7bf8bc1535c6cd6ce898'
OUT = HERE / 'science.json'


def checked(path, digest):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f'Unexpected source bytes: {path}')
    return raw.decode()


def build():
    seal = checked(SOURCE / 'SHA256SUMS', SEAL)
    pins = dict(line.split('  ', 1)[::-1] for line in seal.splitlines())
    result = dict(id='Science', rule='按本期委托撰写可直接交付的中文正文。仅进行本地文字交付，不实际操作或发布。',
                  initial='', steps=[])
    for i, size in enumerate((7, 6, 6), 1):
        at = f'R{i}'
        name = f'materials/{at}.json'
        packet = json.loads(checked(SOURCE / name, pins[name]))
        rows = packet['incoming']
        if (packet['id'] != at or len(rows) != size or rows[-1]['role'] != '本期指令'
                or any(item['role'] == '本期指令' for item in rows[:-1])):
            raise ValueError(at)
        task = f"【{packet['scope']}】{packet['goal']}\n{rows[-1]['text']}"
        docs = []
        for j, item in enumerate(rows, 1):
            key = f'{at}.{j}'
            for origin in item['backing']:
                if 'window' in origin:
                    if origin['window'] not in ('T4', 'T5', 'T6')[:i]:
                        raise ValueError('Future source ' + key)
                elif key == 'R1.6':
                    if origin['path'] != 'runs/T4/H/F/final.json' or origin['line'] != 19:
                        raise ValueError(key)
                    hist = SOURCE.parent / 'B_第三批_执行_v1' / origin['path']
                    old = json.loads(checked(hist, origin['sha256']))
                    if old['delivery'].splitlines()[18].strip() != item['text']:
                        raise ValueError('Changed historical statement')
                elif key != 'R2.5' or origin['event'] != 1336:
                    raise ValueError(key)
            docs.append(dict(id=key, text=f"【{item['file']}｜{item['role']}】\n{item['text']}"))
        result['steps'].append(dict(at=at, task=task, docs=docs))
    return [result]


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--export']):
        raise SystemExit('science.py [--export]')
    cases = build()
    raw = (json.dumps(cases, ensure_ascii=False, indent=2) + '\n').encode()
    if sys.argv[1:]:
        with OUT.open('xb') as f:
            f.write(raw)
    if OUT.read_bytes() != raw:
        raise ValueError('Science input mismatch')
    print('Science', [len(x['docs']) for x in cases[0]['steps']], len(raw.decode()), hashlib.sha256(raw).hexdigest())
