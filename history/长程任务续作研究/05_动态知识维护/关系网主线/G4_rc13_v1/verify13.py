"""Offline checks for local research only. Never enters live inference."""
from local13 import *
import json,unittest,re,subprocess
from subject11 import tr

def deny(*args,**kwargs):raise RuntimeError('no inference allowed in verification')
tr.bridge.gpt_api.complete=deny
tr.bridge.gpt_api.core.invoke=deny
def inventory():
    return {p.relative_to(HERE13).as_posix():pin(p) for p in sorted(HERE13.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.name not in ('.DS_Store','SHA256SUMS')}
def checklinks():
    for p in HERE13.glob('*.md'):
        for url in re.findall(r'\]\(([^)\n]+)\)',p.read_text()):
            if not url.startswith(('http:','https:','#')):
                target=HERE13/url.split('#')[0]
                if url in ('../G4_rc8_S240422ed_v1/archive','../G4_rc8_S240422ed_v1/runs'):
                    require(target.is_dir() and all((target/(f'T{t}.json' if target.name=='archive' else
                            f'T{t}/G/state.json')).is_file() for t in range(1,7)),url)
                else:require(target.is_file(),url)
def reports():
    import inheritance13,audit_scope13,audit_expand13,integrated13,audit_probe13
    for name,mod in [('inheritance',inheritance13),('scope',audit_scope13),('expand',audit_expand13),
                     ('integrated',integrated13),('probe',audit_probe13)]:
        yield name,json.loads(json.dumps(mod.report(),ensure_ascii=False))
def check():
    require(__debug__,'disabled checks')
    start=inventory()
    manifest=read(HERE13.parent/'登记快照_v15.json')
    require(manifest['上一登记']=='登记快照_v14.json' and manifest['版本']=='G4-rc13','pointer')
    require(not manifest['默认切换'],'wrong default')
    listed={}
    for line in (HERE13/'SHA256SUMS').read_text().splitlines():
        h,name=line.split('  ',1);require(name not in listed,'duplicate');listed[name]=h
    require(listed==start and len(start)==manifest['封存条数'],'inventory')
    for name,digest in manifest['核对'].items():require(pin(HERE13.parent/name)==digest,name)
    for f,g in [('gate','01_理论论证与验收约定.md'),('ranking','ranking13.py')]:
        require(pin(HERE13/g)==(HERE13/(f+'.sha256')).read_text().split()[0],f)
    checklinks()
    subprocess.run([sys.executable,'-B','verify12.py'],cwd=P12,check=True)
    suite=unittest.defaultTestLoader.discover(str(HERE13),pattern='test_*13.py')
    tests=unittest.TextTestRunner().run(suite)
    require(tests.wasSuccessful() and tests.testsRun>=46 and not tests.skipped,'regression')
    for name,r in reports():
        require(fmt(r)==fmt(read(HERE13/(name+'_result.json'))),'drift '+name)
        print('recomputed',name,flush=True)
    require(inventory()==start,'offline modification')
    print('sealed G4-rc13',len(start),'files',flush=True)
if __name__=='__main__':check()
