"""No network, subprocess, or inference. Verify sealed files and recompute receipts."""
import json,os,re,sys,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
sys.dont_write_bytecode=True
if not __debug__:raise RuntimeError('requires assertions')
def deny(e,args):
    if e in ('socket.connect','socket.getaddrinfo','subprocess.Popen','os.system','os.posix_spawn'):
        raise RuntimeError('offline only')
    if e=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):raise RuntimeError('read only')
sys.addaudithook(deny)
from study import *
import accounting, fixed_path, postcheck
from audit import judge
def manifest():
    return ''.join(digest(f)+'  '+str(f.relative_to(P))+'\n' for f in sorted(P.rglob('*'))
        if f.is_file() and f!=P/'SHA256SUMS' and f.name!='.DS_Store' and '__pycache__' not in f.parts)
def verify(sealed=True):
    if sealed:assert manifest()==(P/'SHA256SUMS').read_text()
    for f in P.rglob('*.md'):
        for link in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if not link.startswith(('http://','https://','#')):
                assert (f.parent/link.split('#')[0]).exists(),(f,link)
    for path,h in read(M/'登记快照_v2.json')['核对'].items():
        assert digest(M/path)==h
    judge.check()
    gate()
    for m in VARIANTS:step('write',m,False)
    q=accounting.evaluate()
    assert q==read(P/'audit/cost.json')
    assert fmt(postcheck.check_output())+'\n'==(P/'audit/postcheck.json').read_text()
    fixed_path.main()
    v=read(P/'audit/verdict.json')
    k=read(P/'key.json')
    assert set(v)==set(k.values()) and len(v)==5 and set(k)==set(VARIANTS)
    for arm,alias in k.items():
        verdict=v[alias];fp=P/'audit/blind'/(alias+'.json')
        automatic=judge.score(read(fp))
        assert digest(fp)==verdict['file_sha256']
        assert verdict['result']=='PASS' and not automatic['fail'] and not automatic['review']
        assert verdict['fields_correct']==54 and verdict['changed_fields_correct']==7
        for row in automatic['rows']:
            assert not row['altered_stable_fields'] and not row['wrong'] and not row['doubt']
    print('verified final contents, blind codes and linked receipts',q['calls'],q['total'])
    if sealed:assert manifest()==(P/'SHA256SUMS').read_text()
if __name__=='__main__':verify()
