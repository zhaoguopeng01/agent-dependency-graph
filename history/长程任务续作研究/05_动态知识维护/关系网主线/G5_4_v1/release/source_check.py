"""Verify the immutable inputs to the G5.4 local acceptance program."""
import hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LINE=ROOT.parent
V4=LINE.parent/'论文实验线/离线接入_v4'
R1=LINE/'G5_3_研究副本_r1'
OLD=LINE/'G5_3_v1'

def check(ok,msg):
    if not ok:raise AssertionError(msg)
def pin(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(base,name='SHA256SUMS'):
    rows=(base/name).read_text().splitlines()
    seen=set()
    for row in rows:
        h,rel=row.split('  ',1)
        p=base/rel
        check(rel not in seen and p.resolve()==p and p.is_relative_to(base) and h==pin(p),str(p))
        seen.add(rel)
    return {'count':len(rows),'sha256':pin(base/name)}
def frozen():
    check(sys.version_info[:2]==(3,12) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and __debug__,'use python3.12 -I -B -S')
    parents={p.name:verify(p) for p in (OLD,R1,V4)}
    index=LINE/'登记快照_v27.json'
    reg=json.loads(index.read_bytes())
    for rel,h in reg['核对'].items():check(pin(LINE/rel)==h,rel)
    src=V4/'graph/source-lock.json'
    data=json.loads(src.read_bytes())
    for rel,h in data['modules'].values():check(pin(LINE/rel)==h,rel)
    for directory,h in data['manifests'].items():check(pin(LINE/directory/'SHA256SUMS')==h,directory)
    for p in ROOT.rglob('*'):
        check(not p.is_symlink(),p)
        if p.is_file():check(p.stat().st_nlink==1,p)
    return dict(parents=parents,prior=pin(index),closure=pin(src),modules=len(data['modules']),
                inherited_manifests=len(data['manifests']))
def prior():
    result=frozen()
    check(result==json.loads((HERE/'parents.json').read_bytes()),'frozen source drift')
    return result
if __name__=='__main__':
    print(json.dumps(frozen() if '--baseline' in sys.argv else prior(),ensure_ascii=False,indent=2))
