"""Offline verification of the completed P1a and P1b artifacts. No requests to any model."""
from pathlib import Path
import sys,hashlib,json,subprocess
assert __debug__
root=Path(__file__).resolve().parent

def verify_manifest():
    lines=(root/'SHA256SUMS').read_text().splitlines()
    for line in lines:
        h,n=line.split('  ',1)
        assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h,n
    print('Verified',len(lines),'pinned files')

def invoke(where,*args):
    subprocess.run([sys.executable,'-B',*args],cwd=root/where,check=True,stdout=subprocess.DEVNULL)

if __name__=='__main__':
    verify_manifest()
    invoke('a','check.py','replay','v1')
    invoke('a','boundary.py','replay')
    print('P1a original and fixed-table suites OK')
    invoke('b','verify_sources.py')
    for b in ['1','2']:
        invoke('b','experiment.py','replay',b)
        invoke('b','score.py',b)
        invoke('b','qc.py',b)
        invoke('b','diagnosis/isolate.py',b)
        invoke('b','report.py',b)
        print('Replayed and verified batch',b)
    invoke('b','report.py','0')
    invoke('b','ledger.py')
    invoke('b','diagnosis/clarify.py','replay')
    invoke('b','diagnosis/handoff.py','replay')
    diag=[json.loads(f.read_text()) for f in (root/'b/diagnosis').rglob('usage.json')]
    assert len(diag)==35 and sum(u['input']+u['output']for u in diag)==47089
    all_u=[json.loads(f.read_text()) for f in (root/'b/results').rglob('usage.json')]
    assert len({u['thread']for u in all_u})==len(all_u)
    data=json.loads((root/'b/counts0.json').read_text())
    assert sum(c['all_tokens'] for c in data['summary'].values())==sum(u['input']+u['output']for u in all_u)
    assert len(list((root/'b/results').rglob('out.json')))==len(data['scored'])==144
    assert len({u['thread']for u in all_u+diag})==len(all_u)+len(diag)
    verify_manifest()
    print(len(all_u),'independent threads, 144 artifacts. No new model call.')
