"""Authorized T01 experiment only. Separate interpreter per independent trial."""
import sys, subprocess, json, os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
def run(part,arms):
    for a in arms:
        p=Path('runs')/a/('hold.json' if part=='hold' else 'result.json')
        if not p.exists():
            subprocess.run([sys.executable,'-B','study.py',part,a],check=True)
        result=json.loads(p.read_bytes())
        print(a,'receipt',result['total'],result['issue'],flush=True)
if __name__=='__main__':
    seq=json.loads(Path('protocol.lock.json').read_text())['order']
    op=sys.argv[1]
    if op=='hold':run('hold',['U','ABC'])
    elif op=='first':run('write',seq[:1])
    elif op=='rest':
        assert (Path('runs')/seq[0]/'result.json').exists()
        run('write',seq[1:])
    else:raise ValueError(op)
