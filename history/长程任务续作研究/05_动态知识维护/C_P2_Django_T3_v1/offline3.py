"""Rebuild T3 entirely offline and verify its dependencies. No provider launches."""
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
def check(seal=False):
    if not __debug__:raise RuntimeError('enable assertions')
    assert not seal or not (R/'SHA256SUMS').exists()
    baseline={str(p.relative_to(R)):digest(p) for p in paths()}
    if not seal:assert baseline==manifest(R)
    for name in ['C_P2_Django_feedback_v2','C_P2_Django_v1','C_P1c_执行_v1','C_P1_执行_v1','C_信息关系网_最小验证_v1']:
        print(name,len(manifest(R.parent/name)),flush=True)
    links()
    call('t3_run.py','test')
    call('t3_validate.py','3')
    call('decide3.py','3','verify')
    call('ablate.py')
    call('identity_check.py')
    call('lineage3.py')
    call('records3.py')
    old={read(f)['thread'] for tag in ['C_P2_Django_v1','C_P2_Django_feedback_v2'] for f in (R.parent/tag).rglob('usage.json')}
    rows=read(R/'ratings_3.json')['rows']
    threads=set()
    for x in rows:
        home=R/'runs/T3'/x['arm']
        fees=[read(f) for f in home.rglob('usage.json')]
        audits=[read(f)['raw']['audit'] for f in home.glob('*/try*/answer.json')]
        assert len(audits)==len(fees)
        for u in audits:
            assert u['authentication']=='chatgpt' and u['client']=='codex-cli 0.180.0-alpha.2'
            assert u['binary_sha256']==read(R/'lock.json')['pins']['model']['client']
            assert u['base_instructions']==u['developer_instructions']==''
            assert u['local_transport_verified'] and not u['backend_internal_instructions_verified']
        for u in fees:
            assert u['thread'] not in old|threads
            threads.add(u['thread'])
        assert x['total']==sum(u['input']+u['output'] for u in fees) and len(fees)==x['calls']
        assert x['total']==x['maint']+x['reader']
        assert x['issued']==bool(x['reader'])
        assert not x['bad_refs'] and all(s['ok'] for s in x['syntax'])
    assert baseline=={str(p.relative_to(R)):digest(p) for p in paths()}
    if seal:
        with (R/'SHA256SUMS').open('x') as f:
            for file,hashcode in baseline.items():f.write(hashcode+'  '+file+'\n')
    assert baseline==manifest(R)
    print('verified',len(baseline),'files',len(threads),'new calls',sum(x['total'] for x in rows),'tokens',
          'V',sum(x['V'] for x in rows),'A',sum(x['A'] for x in rows))
if __name__=='__main__':check('--seal' in sys.argv)
