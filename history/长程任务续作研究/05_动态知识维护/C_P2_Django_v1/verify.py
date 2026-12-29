"""Offline only. Never launches a new inference request."""
from pathlib import Path
import sys,hashlib,json,re,subprocess,collections
root=Path(__file__).resolve().parent
def verify_hashes(p):
    lines=(p/'SHA256SUMS').read_text().splitlines()
    for line in lines:
        sha,f=line.split('  ',1)
        assert hashlib.sha256((p/f).read_bytes()).hexdigest()==sha,f
    return len(lines)
def verify_totals():
    threads=set()
    for tag in ['demo','runs/T1','uncut/T1','runs/T2','uncut/T2']:
        home=root/tag
        fees=[json.loads(f.read_text())for f in home.rglob('usage.json')]
        assert not list(home.rglob('unresolved.json'))
        for fee in fees:
            assert fee['thread']not in threads and fee['window']==475000
            threads.add(fee['thread'])
        cost=sum(x['input']+x['output']for x in fees)
        if tag!='demo':
            rows=[json.loads(f.read_text())for f in home.glob('*/result.json')]
            assert len(rows)==5 and sum(z['total']for z in rows)==cost
        print(tag,len(fees),'calls',cost,'tokens')
    print('unique threads',len(threads))
def run(d,*args):
    subprocess.run([sys.executable,'-B',*args],cwd=d,check=True,stdout=subprocess.DEVNULL)
def docs():
    for f in [root/'00_阶段结论.md',root/'01_过程与边界.md',root/'02_失真与历史依据.md',*list((root/'逐组记录').glob('*.md'))]:
        for link in re.findall(r'\]\(([^)]+)\)',f.read_text()):
            if link.startswith(('https:','http:','#')):continue
            assert (f.parent/link.split('#')[0]).exists(),(f,link)
def main():
    assert __debug__ and (root/'meter_cache/fb374d419588a4632f3f557e76b4b70aebbca790').exists()
    print('P2 manifest',verify_hashes(root))
    for name in ['C_P1_执行_v1','C_P1c_执行_v1','C_信息关系网_最小验证_v1']:
        print(name,verify_hashes(root.parent/name))
    run(root/'sources','freeze.py')
    run(root.parent/'C_信息关系网_最小验证_v1','check.py')
    run(root,'trial.py','test')
    for i in ('1','2'):
        run(root,'audit.py' if i=='1' else 'budget_audit.py',i)
        run(root,'judge.py',i,'verify')
        run(root,'trace.py' if i=='1' else 'budget_trace.py',i)
        run(root,'uncut.py','replay',i)
        run(root,'assess.py',i,'verify')
    run(root,'coverage.py')
    run(root,'hold_test.py')
    run(root,'evidence_checks.py')
    run(root,'measures.py')
    run(root,'exhibit.py')
    verify_totals()
    docs()
    verify_hashes(root)
    print('offline replay OK')
if __name__=='__main__':main()
