"""Offline only. A successful replay checks the recorded outcomes, including failures."""
from local14 import *
from subject11 import tr
import re,subprocess,unittest,json
from statistics import median
from unittest.mock import patch
def deny(*a,**kw):raise RuntimeError('offline')
tr.bridge.gpt_api.complete=deny
tr.bridge.gpt_api.core.invoke=deny
def inventory():
    return {p.relative_to(HERE14).as_posix():pin(p) for p in sorted(HERE14.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts and p.name not in ('.DS_Store','SHA256SUMS')}
def reports():
    import comparison14,audit_work14,audit_live14,audit_static14,real14,audit_scope13,audit_expand13
    from network14 import Network14
    for label,mod in [('real',real14),('work',audit_work14),('actions',audit_live14),('static',audit_static14),('comparison',comparison14)]:
        yield label,json.loads(json.dumps(mod.report(),ensure_ascii=False))
    with patch.object(audit_scope13,'Network13',Network14),patch.object(audit_expand13,'Network13',Network14):
        reuse=audit_expand13.report()
        require(reuse==read(P13/'expand_result.json'),'grouping regression')
        yield 'groups',reuse
def links():
    for p in HERE14.glob('*.md'):
        for u in re.findall(r'\]\(([^)\n]+)\)',p.read_text()):
            if not u.startswith(('http:','https:','#')):require((HERE14/u.split('#')[0]).is_file(),u)
def check():
    require(__debug__,'disabled checks')
    start=inventory()
    manifest=read(HERE14.parent/'登记快照_v16.json')
    require(manifest['上一登记']=='登记快照_v15.json' and manifest['版本']=='G4-rc14' and not manifest['默认切换'],'pointer')
    rows=[line.split('  ',1) for line in (HERE14/'SHA256SUMS').read_text().splitlines()]
    require(start=={f:h for h,f in rows} and len(start)==len(rows)==manifest['封存条数'],'inventory')
    for p,h in manifest['核对'].items():require(pin(HERE14.parent/p)==h,p)
    for f in ['gate','capacity']:
        h,path=(HERE14/(f+'.sha256')).read_text().strip().split('  ',1)
        require(pin(HERE14/path)==h,f)
    links()
    cpu=read(HERE14/'cpu_result.json');require(cpu['repeats']==len(cpu['raw'])==9 and
        all(v==median(r[k] for r in cpu['raw']) for k,v in cpu['median_ms'].items()),'cost record')
    subprocess.run([sys.executable,'-B','verify13.py'],cwd=P13,check=True)
    suite=unittest.defaultTestLoader.discover(str(HERE14),pattern='test_*14.py')
    r=unittest.TextTestRunner().run(suite)
    require(r.wasSuccessful() and not r.skipped and r.testsRun>=43,'local tests')
    for label,data in reports():
        require(fmt(data)==fmt(read(HERE14/(label+'_result.json'))),'drift '+label)
        print('recomputed',label,flush=True)
    require(inventory()==start,'offline drift')
    print('sealed G4-rc14',len(start),'files',flush=True)
if __name__=='__main__':check()
