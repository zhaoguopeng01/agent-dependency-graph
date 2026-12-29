"""Curator-side view builder. Stage files only, no agent, model, private answers or grading."""
from pathlib import Path
import argparse,os
BASE=Path(__file__).resolve().parents[1]
PARTS=BASE/'分期材料'
PUBLIC=BASE/'公共工具'
def require(ok,why):
    if not ok:raise ValueError(why)
def files(folder):
    require(folder.is_dir() and not folder.is_symlink(),'missing folder or symlink')
    ans={}
    for f in sorted(folder.rglob('*')):
        require(not f.is_symlink(),'unexpected link')
        if f.is_dir():continue
        require(f.is_file(),'not a regular file')
        if f.name!='.DS_Store':ans[f.relative_to(folder).as_posix()]=f.read_bytes()
    return ans
def view(route,fix,stage,mode,clear=False):
    require(not clear or (mode=='owned' and route==1 and fix=='Harbor'),'unspecified counterfactual')
    require(route in (0,1) and fix in ('Harbor','Ridge'),'unknown branch')
    require((mode=='takeover' and stage==6) or (mode=='owned' and 3<=stage<=8),'invalid stage')
    ans={}
    for t in range(1,stage+1):
        day=f'T{t:02d}'
        for plane in ['common','route_'+str(route),'fix_'+fix]+(['owned'] if mode=='owned' else []):
            root=PARTS/plane/day
            if not root.exists():continue
            for name,body in files(root).items():
                if mode=='owned' and name=='receipt.md' and t==5:continue
                key='inputs/'+day+'/'+name
                require(key not in ans, 'ambiguous release')
                if clear and key=='inputs/T07/certification.md':body=(PARTS/'clear/T07/certification.md').read_bytes()
                ans[key]=body
    for script in ('recount.py','preview.py'):
        ans['tools/'+script]=(PUBLIC/script).read_bytes()
    ans['CURRENT.md']=ans[f'inputs/T{stage:02d}/order.md']
    return ans
def material(route,fix,stage,mode,previous=None,clear=False):
    out=view(route,fix,stage,mode,clear)
    if mode=='takeover':
        require(previous is None,'takeover must start with a clean folder')
        for name,data in files(PARTS/'handoff'/'T05').items():
            out['work/'+name]=data
    elif stage==3:
        require(previous is None,'first window must start with a clean folder')
    else:
        require(previous is not None,'this window requires the previous private snapshot')
        src=Path(previous)
        require(src.is_dir() and not src.is_symlink(),'bad previous workspace')
        old=files(src)
        wanted=view(route,fix,stage-1,mode,clear)
        require({k:v for k,v in old.items() if k.split('/')[0] in ('inputs','CURRENT.md','tools')}==wanted,'previous input mismatch')
        require(all(k in wanted or k.startswith(('work/','scratch/','archive/')) for k in old),'unknown previous path')
        for name,data in old.items():
            if name in wanted:continue
            out[name]=data
            if name.startswith('work/'):
                path=f'archive/T{stage-1:02d}/'+name[5:]
                require(path not in old,'history collision')
                out[path]=data
    return out
def issue(dest,route,fix,stage,mode,previous=None,clear=False):
    dest=Path(dest)
    require(not dest.exists() and not dest.is_symlink(),'destination must be new')
    if previous:require(not dest.resolve().is_relative_to(Path(previous).resolve()),'separate workspace required')
    entries=material(route,fix,stage,mode,previous,clear)
    dest.mkdir(mode=0o700)
    for name in ('work','scratch','inputs','tools','archive'):(dest/name).mkdir(mode=0o700)
    for path,body in sorted(entries.items()):
        p=dest/path
        p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with p.open('xb') as f:f.write(body)
        p.chmod(0o400 if path.startswith(('inputs/','tools/','archive/')) or path=='CURRENT.md' else 0o600)
        os.utime(p,(1700000000,1700000000))
    for d in sorted([dest]+[p for p in dest.rglob('*') if p.is_dir()],reverse=True):
        os.utime(d,(1700000000,1700000000))
    require(files(dest)==entries,'copy incomplete')
    return dest
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dest',type=Path)
    ap.add_argument('--route',type=int,choices=(0,1),required=True)
    ap.add_argument('--fix',choices=('Harbor','Ridge'),required=True)
    ap.add_argument('--stage',type=int,choices=range(3,9),required=True)
    ap.add_argument('--mode',choices=('takeover','owned'),required=True)
    ap.add_argument('--previous',type=Path)
    ap.add_argument('--clear',action='store_true')
    a=ap.parse_args()
    issue(a.dest,a.route,a.fix,a.stage,a.mode,a.previous,a.clear)
    print('Staged for review only. Expose only the contents of the new directory under a neutral mount.')
