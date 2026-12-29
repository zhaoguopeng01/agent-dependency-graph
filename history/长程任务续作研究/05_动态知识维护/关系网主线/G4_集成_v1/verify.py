"""Static provenance validation and ordered deterministic offline replays."""
import hashlib, json, re, subprocess, sys, os
from pathlib import Path
from statistics import median

HERE=Path(__file__).resolve().parent
os.chdir(HERE)
if not __debug__:raise RuntimeError('assertions required')
env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def obj(p):return json.loads(Path(p).read_bytes())
def check_gate(i):
    paths=[]
    for row in Path(f'gates/{i}.sha256').read_text().splitlines():
        h,p=row.split('  ',1)
        choices=[Path(f'gates/{i}')/p,Path(f'gates/{i}')/Path(p).name,Path(p)]
        path=next(x for x in choices if x.is_file())
        assert sha(path)==h,(path,h,sha(path))
        paths.append(str(path))
    print('snapshot',i,len(paths),'OK')
def audit():
    for i in range(3):check_gate(i)
    r=obj('output/compat.json')
    assert len({h for a in r['rows'] for k,h in a['steps']})==14 and r['requests']==16
    old=obj('output/air_cost.json')
    new=obj('output/patch_cost.json')
    assert all(sha(path)==val for path,val in new['source'].items())
    for cost in [old,new['air']]:
        assert len({r['sha256'] for r in cost['sizes'].values()})==1
        for k,v in cost['samples'].items():
            assert len(v)==7 and round(median(x['cpu'] for x in v),3)==cost['medians'][k]['cpu']
    assert old['sizes']['G4-AB']['sha256']==new['air']['sizes']['G4-AB']['sha256']
    assert obj('output/air_profile.json')['source']['core.py']==sha('gates/2/core.py')
    assert obj('output/t01_stats.json')['source_checks']['plan']==sha('reports/T01_预先约定.md')
    for f in Path('.').rglob('*.md'):
        for url in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if not url.startswith(('http','mailto:','#')):
                assert (f.parent/url.split('#')[0]).exists(),(str(f),url)
    s0,s1,s2=[Path(f'gates/{i}/core.py').read_text() for i in range(3)]
    assert s1.startswith(s0) and s2.startswith(s1)
    rebuilt=s2.replace('p,c,mask in reversed','p,c,mask,_ in reversed').replace('append((parent,child,prior))','append((parent,child,prior,mask))')
    assert Path('core.py').read_text().startswith(rebuilt)
    print('costs, lineage, links OK')
def check_seal():
    seal=Path('SHA256SUMS')
    if not seal.exists():raise ValueError('sealed manifest absent')
    expect=dict(line.split('  ',1)[::-1] for line in seal.read_text().splitlines())
    files={str(p):sha(p) for p in sorted(Path('.').rglob('*')) if p.is_file() and p!=seal and p.name!='.DS_Store' and '__pycache__' not in p.parts}
    assert files==expect, sorted(k for k in set(files)|set(expect) if files.get(k)!=expect.get(k))
    print('verified',len(files),'files')
def replay():
    for phase in ('0','1a','1b','1c','2dev','2lvk','2air','2checks','2patch','2t01'):
        answer=subprocess.run([sys.executable,'-B','run.py',phase],env=env,text=True,stdout=subprocess.PIPE,check=True)
        print(answer.stdout.strip().splitlines()[-1],flush=True)
if __name__=='__main__':
    check_seal()
    audit()
    subprocess.run([sys.executable,'-B','../核对登记.py'],env=env,check=True)
    if '--replay' in sys.argv:replay()
    check_seal()
