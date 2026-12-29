"""Read-only. No model access. Regenerate all deterministic tables and check both receipts and previous snapshots."""
from book5 import *
from cost5 import structural
from outcomes5 import position_result
from tables5 import table
def manifest():
    return ''.join(digest(p)+'  '+str(p.relative_to(HERE))+'\n' for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('.DS_Store','SHA256SUMS') and '__pycache__' not in p.parts)
def verify(sealed=True):
    if sealed:
        assert (HERE/'SHA256SUMS').read_text()==manifest()
        q=read(HERE.parent/'登记快照_v6.json')
        for f,h in q['核对'].items():assert digest(HERE.parent/f)==h
    assert read(PIN)==plan()
    b=book(3);assert read(HERE/'budget.json')==b
    assert b['spent']['count']==31962 and b['spent']['n']==8
    p=position_result()
    assert fmt(p)==fmt(read(HERE/'r1.check.json'))
    assert table()==(HERE/'02_逐项核查.md').read_text()
    cpu=read(HERE/'cpu.json')
    assert cpu['rows']==structural()
    for name,x in cpu['raw'].items():assert len(x)==15 and all(v>0 for v in x) and statistics.median(x)==cpu['median'][name]
    q=read(HERE/'offline_gate.json')
    assert all(x['G']==x['without_joint'] for x in q['comparison'])
    assert all(read(FOLDER/f'b{j}'/'gate.json')['proceed'] for j in (1,2,3))
    strict=read(FOLDER/'b2'/'judge.json')
    for arm in 'CG':
        assert sum(strict[x['code']]['strict'] for x in read(FOLDER/'b2'/'gate.json')['rows'] if x['arm']==arm)==1
    links=0
    for f in HERE.rglob('*.md'):
        for dest in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if not dest.startswith(('https://','http://','#')):
                assert (f.parent/dest.split('#')[0]).is_file(),(f,dest)
                links+=1
    print('OK: preprocessing, 87 conditions, functions, 54 positions, intervention, approvals and rollups',links,'links')
    if sealed:assert (HERE/'SHA256SUMS').read_text()==manifest()
if __name__=='__main__':verify('--pre' not in sys.argv)
