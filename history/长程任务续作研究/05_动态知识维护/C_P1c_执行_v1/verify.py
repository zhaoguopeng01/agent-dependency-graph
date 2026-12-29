"""Offline integrity and replay. Run with python3 -B verify.py."""
from pathlib import Path
import hashlib, subprocess, sys, json, re
assert __debug__
root=Path(__file__).resolve().parent
def manifest(p):
    lines=(p/'SHA256SUMS').read_text().splitlines()
    for line in lines:
        expected,name=line.split('  ',1)
        assert hashlib.sha256((p/name).read_bytes()).hexdigest()==expected,name
    return len(lines)
def run(*args):
    subprocess.run([sys.executable,'-B',*args],cwd=root,check=True,stdout=subprocess.DEVNULL)
def tally():
    seen=set()
    for folder,count in [('development',6),('runs',120),('scope/trials',12)]:
        rows=list((root/folder).rglob('out.json'))
        assert len(rows)==count
        assert not list((root/folder).rglob('unresolved.json'))
        used=list((root/folder).rglob('usage.json'))
        tx=[json.loads(f.read_text())for f in used]
        for x in tx:
            assert x['thread']not in seen
            seen.add(x['thread'])
        total=sum(x['input']+x['output']for x in tx)
        assert sum(json.loads(f.read_text())['total']for f in rows)==total
        print(folder,'outputs',len(rows),'unique calls',len(tx),'tokens',total)
        if folder=='runs':
            result=json.loads((root/'results.json').read_text())['pooled']
            for key,value in [('total',total),('calls',len(tx))]:
                assert result['main'][key]+result['diagnostic'][key]==value
    for doc in root.rglob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)',doc.read_text()):
            if not link.startswith(('http','#')):assert (doc.parent/link.split('#')[0]).exists(),link
def main():
    print('P1c files',manifest(root),'P1ab files',manifest(root.parent/'C_P1_执行_v1'))
    run('regression.py','replay')
    for w in 'abc':
        run('runner.py','replay',w)
        run('audit.py',w)
    run('summary.py')
    run('links.py')
    run('guard.py')
    for b in ('1','2'):run('scope/probe.py','replay',b)
    run('scope/probe.py','check')
    run('account.py')
    tally()
    manifest(root)
    print('Offline replay OK')
if __name__=='__main__':main()
