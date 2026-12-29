"""Offline preparation-only consistency checker. Does not import a research method or invoke a model."""
from pathlib import Path
import ast,hashlib,json,subprocess,sys,re,zipfile
ROOT=Path(__file__).resolve().parent
DIGEST=ROOT/'SHA256SUMS'
ACTOR=ROOT/'科研任务/对外样例'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory():
    results={}
    for p in sorted(ROOT.rglob('*')):
        name=p.relative_to(ROOT)
        if any(s.startswith('.') or s=='__pycache__' for s in name.parts):continue
        need(not p.is_symlink(),str(p))
        if p==DIGEST or p.suffix=='.zip' or not p.is_file():continue
        if name.parts[:2]==('内部核验','首稿留档') and p.suffix=='.py':continue
        results[name.as_posix()]=digest(p)
    return results
def manifest(data):
    return ''.join(v+'  '+k+'\n' for k,v in sorted(data.items()))
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def run(module,*args):
    s=subprocess.run([sys.executable,'-I','-S','-B',str(ROOT/module),*args],cwd=ROOT,stdout=subprocess.PIPE,text=True,check=True)
    return s.stdout
def smoke():
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site and __debug__,'use python3 -I -S -B')
    dataset=inventory()
    need(DIGEST.read_text()==manifest(dataset),'inventory differs from SHA256SUMS')
    for name,h in dataset.items():
        p=ROOT/name
        if p.suffix=='.py':ast.parse(p.read_bytes())
        elif p.suffix=='.json':load(p)
        elif p.suffix=='.md':
            for match in re.findall(r'\]\(([^)]+)\)',p.read_text()):
                t=match.split('#')[0].strip('<>')
                if not t or t.startswith(('https://','http://')):continue
                if t.startswith('../../../关系网主线/') and not (ROOT/'../../关系网主线').is_dir():continue
                need((p.parent/t).exists(),f'unresolved reference in {name}: {t}')
    print('Inventory and local references verified',len(dataset))
    def stage():
        run('科研任务/生成与发放/build_case.py')
        run('独立验收/复算.py','--check')
        run('独立验收/验收自检.py')
        run('费用与规模/分词核算.py')
        run('费用与规模/成本情景.py')
    stage()
    proof=load('独立验收/复算.json')
    need([len(proof[k]) for k in ('sha256','prelude','baseline','cells','clear')]==[46,4,2,12,2],'wrong sample size')
    stats=load('独立验收/自检结果.json')
    need([len(stats[k]) for k in ('negative_controls','isolation','rules','transition_checks')]==[30,13,5,9],'coverage')
    price=load('费用与规模/成本情景.json')
    need(price['usd']['central']['costs']['all_stages']['cap']==99,'cost ceiling')
    need(abs(price['usd']['central']['costs']['first_two']['before_cap']-1.530975)<1e-9,'first batch')
    fp=load('普通检索与MemFSM/04_公开来源指纹.json')
    for rec in load('普通检索与MemFSM/06_公开入口分支实核.json'):
        path=rec['source'].split('/'+fp['commit']+'/')[1]
        need(fp['files'][path]['sha256']==rec['sha256'],'MemFSM check mismatch')
    need(len(fp['files'])==32,'MemFSM source inventory')
    review=load('MAGE接入/离线核对结果.json')
    need(review['verified_texts']==50 and review['parsed_python']==46,'MAGE check mismatch')
    print('Reproduced public data, independent truth, grading fixtures, stored counts and expense scenarios.')
    pub={p.relative_to(ACTOR).as_posix():digest(p) for p in ACTOR.rglob('*') if p.is_file() and p.name!='.DS_Store'}
    need(len(pub)==32 and set(name.split('/')[0] for name in pub)=={'CURRENT.md','tools','inputs','work'},'published file boundaries')
    need(all('T07' not in n and 'T08' not in n and 'route_' not in n and 'fix_' not in n for n in pub),'future leak')
    for name,items in [('T06-操作者样例.zip',pub),('论文实验准备-v3-仅供评审.zip',{**dataset,'SHA256SUMS':digest(DIGEST)})]:
        dest=ROOT/name
        if dest.exists():
            with zipfile.ZipFile(dest) as z:
                need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'archive integrity')
                check={u.filename:hashlib.sha256(z.read(u)).hexdigest() for u in z.infolist() if not u.is_dir()}
                need(check==items,'archive mismatch '+name)
                dirs={u.filename for u in z.infolist() if u.is_dir()}
                need(dirs==({'scratch/','archive/'} if items is pub else {'科研任务/对外样例/scratch/','科研任务/对外样例/archive/'}),'directory inventory')
                print(name,'verified',len(check))
    need(inventory()==dataset,'verification wrote into stored fixtures')
    print('No model, client, network, external method or paid service run.')
if __name__=='__main__':smoke()
