"""Verify the sealed original, the qualification, the branch and its adjudication, with no model calls."""
from pathlib import Path
import sys,hashlib,subprocess,re
R=Path(__file__).resolve().parent
SUM=R/'SHA256SUMS'
def snapshot():
    return ''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(R))+'\n'
      for p in sorted(R.rglob('*')) if p.is_file() and p!=SUM and p.name!='.DS_Store' and '__pycache__' not in p.parts)
def check_links():
    for p in R.glob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if link.startswith(('http:','https:','#')):continue
            assert (p.parent/link.split('#')[0]).is_file(),(p,link)
def run(*args):
    print('checking',*args,flush=True)
    subprocess.run([sys.executable,'-B',*args],cwd=R,check=True,stdout=subprocess.DEVNULL)
def verify(seal):
    if not __debug__:raise RuntimeError('assertions required')
    start=snapshot()
    if seal:assert not SUM.exists()
    else:assert start==SUM.read_text()
    check_links()
    run('../C_P2_Django_T3_v1/offline3.py')
    run('check.py')
    run('postcheck.py')
    run('judge.py','verify')
    run('audit_report.py')
    import json
    actual=json.loads((R/'audit/case.json').read_text())
    verdict=json.loads((R/'verdict.json').read_text())
    assert actual['new_calls']==1 and not actual['bad_refs'] and not actual['missing_in_used']
    assert actual['this_branch']==actual['copied_maintenance']+actual['fresh_reader']
    assert actual['combined_all_unique_tokens']==actual['historical_three']+actual['fresh_reader']
    assert actual['combined_all_unique_tokens']==actual['branch_three']+actual['prior_retry']
    assert snapshot()==start
    if seal:
        with SUM.open('x') as f:f.write(start)
    assert snapshot()==SUM.read_text()
    print('verified',len(start.splitlines()),'files; V',verdict['V'],'A',verdict['A'],'tokens',actual['this_branch'],'new',actual['fresh_reader'])
if __name__=='__main__':verify('--seal' in sys.argv)
