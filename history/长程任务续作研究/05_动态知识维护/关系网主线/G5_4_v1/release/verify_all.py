"""Reproduce the development, supervision and release runs without touching the records."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,subprocess,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source_check import HERE,ROOT,LINE,verify,pin,check,prior
TESTS=[
    ('verify54.py','development.json'),
    ('supervision/checks.py','supervision/full.json'),
    ('supervision/extended.py','supervision/more.json'),
    ('supervision/regressions.py','supervision/regressions.json'),
    ('supervision/final_guard.py','supervision/guard.json'),
    ('release/conformance.py','release/trace.json'),
    ('release/cold_replay.py','release/fresh.json'),
    ('release/manuscript.py','release/work_reads.json'),
    ('release/replay_unstructured.py','release/alerts.json'),
    ('release/heritage.py','release/legacy.txt')]
def validate():
    pre=prior()
    verify(HERE,'acceptance.sha256')
    core=pin(ROOT/'g54.py')
    check(core=='475bb398b61805044e2758b695c05f062375b12ccaa7e9434b8775ebb1d58547','version')
    n=0
    for test,archive in TESTS[1:5]:
        record=json.loads((ROOT/archive).read_bytes())
        check(record['test_digest']==pin(ROOT/test),test)
        check((record['files']['g54.py'] if 'files' in record else record['source_digest'])==core,test)
        check(record['tested']==record['passed']==len(record['cases']),test)
        n+=record['tested']
    check(n==26,'audit count')
    return dict(sha256=core,supervised=n,parent_files=sum(v['count'] for v in pre['parents'].values()))
def registration():
    doc=json.loads((LINE/'登记快照_v28.json').read_bytes())
    check(doc['上一登记']=='登记快照_v27.json' and doc['版本']=='G5.4','registry')
    check('G5_4_v1/SHA256SUMS' in doc['核对'],'registry scope')
    for name,h in doc['核对'].items():
        path=LINE/name
        check(path.resolve()==path and path.is_relative_to(LINE) and pin(path)==h,name)
    new=verify(ROOT)
    check(doc['封存条数']==new['count'],'release count')
    return new
def match(pair):
    test,archive=pair
    with tempfile.TemporaryDirectory(prefix='g54verify_') as tmp:
        proc=subprocess.run([sys.executable,'-I','-B','-S',str(ROOT/test)],cwd=(ROOT/test).parent,
           env={'HOME':tmp,'TMPDIR':tmp,'PATH':'/usr/bin:/bin:/usr/sbin:/sbin','LANG':'en_US.UTF-8'},
           capture_output=True,timeout=480)
        check(proc.returncode==0,(test,proc.stderr.decode()[-900:],proc.stdout.decode()[-320:]))
        expected=(ROOT/archive).read_bytes()
        check(proc.stdout==expected,(test,'output differs',archive))
        return test
def repeat():
    with ThreadPoolExecutor(max_workers=3) as pool:
        for name in pool.map(match,TESTS):print('OK',name,flush=True)
if __name__=='__main__':
    initial=(registration(),validate())
    repeat()
    check(initial==(registration(),validate()),'source drift')
    print(json.dumps(dict(release=initial[0],audit=initial[1],matched=len(TESTS)),indent=2))
