"""Read-only local acceptance script. No agents. No network."""
import hashlib,json,sys,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def verify(root):
    count=0
    for line in (root/'SHA256SUMS').read_text().splitlines():
        code,path=line.split('  ',1)
        need(code==sha(root/path),path)
        count+=1
    return count
def same(file,result):
    want=read(ROOT/file)
    need(want==json.loads(json.dumps(result,ensure_ascii=False)),file)
def check():
    need(__debug__,'enable assertions')
    seals={k:verify(ROOT.parent/('G4_rc'+k+'_v1')) for k in ['4','5','6','7','8','8_S240422ed','9']}
    old=read(ROOT.parent/'G4_rc9_v1/版本记录.json')
    need(sha(ROOT.parent/'G4_rc8_S240422ed_v1/archive/brief.json')==old['原任务'],'task drift')
    need(sha(ROOT/'01_局部验收约定.md')==(ROOT/'gate.sha256').read_text().split()[0],'gate changed')
    for v in (11,12):
        record=ROOT.parent/f'登记快照_v{v}.json'
        if v==12 and not record.exists():continue
        for name,h in read(record)['核对'].items():need(sha(ROOT.parent/name)==h,name)
    if (ROOT/'SHA256SUMS').exists():
        count=verify(ROOT)
        need(count==len([p for p in ROOT.iterdir() if p.is_file()])-1,'missing from inventory')
    import audit10,auto10,integrated10,test_guard10,test_lookup10,test_edges10,stability10,gaps10
    same('maintenance.json',audit10.validate())
    same('refill_result.json',auto10.measured())
    same('joint_result.json',integrated10.report())
    same('guard_result.json',test_guard10.report())
    same('lookup_result.json',test_lookup10.measure())
    same('edges_result.json',test_edges10.report())
    same('stability_result.json',{'unaligned':stability10.probe(False),'aligned':stability10.probe()})
    same('gaps_result.json',gaps10.measure())
    suite=unittest.defaultTestLoader.discover(str(ROOT),pattern='test_*10.py')
    r=unittest.TextTestRunner(verbosity=1).run(suite)
    need(r.wasSuccessful(),'unit tests')
    subprocess.run([sys.executable,'-B',str(ROOT/'clause10.py')],cwd=ROOT,check=True)
    print('Verified',r.testsRun,'main checks + clause regressions, 8 data files. Prior archives',seals,sum(seals.values()))
if __name__=='__main__':check()
