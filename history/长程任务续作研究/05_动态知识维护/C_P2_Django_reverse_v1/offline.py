"""No provider calls. Verify all manifests, source links, frozen selection, controls, outcomes and reports."""
import sys,re,subprocess,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SUM=ROOT/'SHA256SUMS'
def read(name):return json.loads((ROOT/name).read_text())
def snapshot():
    return ''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(ROOT))+'\n'
      for p in sorted(ROOT.rglob('*')) if p.is_file()and p!=SUM and p.name!='.DS_Store' and '__pycache__' not in p.parts)
def call(*cmd):
    print('checking',*cmd,flush=True)
    subprocess.run([sys.executable,'-B',*cmd],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
def verify(save=False):
    assert __debug__
    before=snapshot()
    if save:assert not SUM.exists()
    else:assert before==SUM.read_text()
    for p in ROOT.glob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if link.startswith(('http:','https:','#')):continue
            assert (p.parent/link.split('#')[0]).is_file(),(p.name,link)
    if '--deep' in sys.argv:call('../C_P2_Django_identity_v1/offline.py')
    call('audit/sensitivity.py')
    call('-c','from execute import qualify,gate; qualify(); gate()')
    call('score.py','verify')
    call('counter.py')
    call('render.py')
    q=read('verdict.json')
    assert q['calls']==4 and q['total']==sum(v['total']for v in q['rows'].values())
    assert q['extra_tokens']==q['extra_maint']+q['extra_reader']
    assert q['P_all_requests_and_result_equal_G']
    sens=read('audit/sensitivity.json')
    for k,plan in read('audit/links.json').items():
        for a,field in [('whole_file','full'),('missing_block','block_diagnostic')]:
            direct=sens[k][a]['all_paths']
            assert direct['seeds']==plan[field]['trigger']
            assert direct['P_minus_U']==plan[field]['direct_extra'] and direct['G_minus_P']==plan[field]['only_by_item']
            assert direct['G_minus_U']==plan[field]['extra']
    assert before==snapshot()
    if save:
        with SUM.open('x')as handle:handle.write(before)
    assert snapshot()==SUM.read_text()
    print('verified',len(before.splitlines()),'files',q['calls'],'real calls',q['total'],'tokens',[(a,r['V'],r['A'])for a,r in q['rows'].items()])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    verify('--seal'in sys.argv)
