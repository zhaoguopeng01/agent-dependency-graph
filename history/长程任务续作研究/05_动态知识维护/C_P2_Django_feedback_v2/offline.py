"""Rebuild from sealed requests/responses offline. No live calls."""
from pathlib import Path
import subprocess,sys,hashlib,json,re
R=Path(__file__).resolve().parent
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(base):
    recorded={}
    for line in (base/'SHA256SUMS').read_text().splitlines():
        value,file=line.split('  ',1)
        assert file not in recorded and digest(base/file)==value,file
        recorded[file]=value
    return recorded
def paths():return sorted(p for p in R.rglob('*')if p.is_file()and p.name not in ['.DS_Store','SHA256SUMS']and '__pycache__'not in p.parts)
def call(*args):
    print('checking',*args,flush=True)
    subprocess.run([sys.executable,'-B',*args],check=True,cwd=R,stdout=subprocess.DEVNULL)
def links():
    for f in [*R.glob('*.md'),*(R/'逐组核查').glob('*.md')]:
        for url in re.findall(r'\]\(([^)]+)\)',f.read_text()):
            if url.startswith(('http:','https:','#')):continue
            assert (f.parent/url.split('#')[0]).is_file(),(f,url)
def read(p):return json.loads(p.read_text())
def check():
    assert __debug__
    m=manifest(R)
    assert set(m)=={str(p.relative_to(R))for p in paths()}
    print('v2',len(m),flush=True)
    prior=R.parent/'C_P2_Django_v1'
    for name in ['C_P2_Django_v1','C_P1c_执行_v1','C_P1_执行_v1','C_信息关系网_最小验证_v1']:
        print(name,len(manifest(R.parent/name)),flush=True)
    call('preflight.py')
    call('prior.py')
    threads=set()
    old={read(f)['thread']for f in prior.rglob('usage.json')}
    for i in ('1','2'):
        call('verify_step.py',i)
        call('decide.py',i,'verify')
        call('records.py',i)
        fees=[read(f) for f in (R/'runs'/('T'+i)).rglob('usage.json')]
        for x in fees:
            assert x['thread']not in threads|old
            threads.add(x['thread'])
        rows=read(R/f'ratings_{i}.json')['rows']
        cost=sum(x['input']+x['output']for x in fees)
        assert sum(x['total']for x in rows)==cost and sum(x['calls']for x in rows)==len(fees)
        print('T'+i,'tokens',cost,'calls',len(fees),'V',sum(x['V']for x in rows),'A',sum(x['A']for x in rows),flush=True)
    call('compare.py')
    call('lineage.py')
    call('volume.py')
    links()
    assert m==manifest(R)
    print('verified',len(threads),'unique new threads')
if __name__=='__main__':
    if '--seal' in sys.argv:
        assert not (R/'SHA256SUMS').exists()
        links()
        (R/'SHA256SUMS').write_text(''.join(digest(p)+'  '+str(p.relative_to(R))+'\n' for p in paths()))
    check()
