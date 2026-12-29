"""Independent freeze check, read-only. Usage: python3.12 -I -B -S 00_check_origin.py"""
from pathlib import Path
import json
import hashlib
import sys

here = Path(__file__).resolve().parent
area = here.parents[1]
root = area.parent
pin = "5862df52f5020e028669f4b91a34a040fd5bbca06b52d2f1d3a4e74aaa0fe4cc"
def require(ok, why):
    if not ok:
        raise ValueError(str(why))

def digest(path, expected=None):
    require(path.is_file() and path.resolve()==path and path.is_relative_to(root)
            and path.stat().st_nlink == 1, path)
    h=hashlib.sha256(path.read_bytes()).hexdigest()
    require(expected in (None,h), path)
    return h

def check_release(n, expected):
    path = area/f'登记快照_v{n}.json'
    h = digest(path,expected)
    obj = json.loads(path.read_bytes())
    for name,value in obj['核对'].items():
        digest(area/name,value)
    return dict(sha256=h, entries=len(obj['核对'])),obj

def check_list(name, expected, count=None):
    d=area/name
    sums=d/'SHA256SUMS'
    h=digest(sums,expected)
    names=set()
    for row in sums.read_text(encoding='utf-8').splitlines():
        want,p=row.split('  ',1)
        require(p not in names and (d/p).is_relative_to(d), p)
        digest(d/p,want)
        names.add(p)
    require(count in (None,len(names)),name)
    allfiles={str(p.relative_to(d)) for p in d.rglob('*') if p.is_file()}
    require(names|{'SHA256SUMS'}==allfiles,sorted(allfiles^names))
    return dict(sha256=h, entries=len(names), unlisted=[])

def report():
    v29,r29=check_release(29,pin)
    v28,r28=check_release(28,r29['核对']['登记快照_v28.json'])
    sets={}
    for d,c,reg in [('G5_5_v1',110,r29),('G5_4_v1',44,r28),('G5_3_研究副本_r1',None,r28)]:
        if c is not None: require(c==reg['封存条数'],d)
        sets[d]=check_list(d,reg['核对'][d+'/SHA256SUMS'],c)
    deps = {'论文实验线/离线接入_v4/graph/adapter.py':'048851401b23f06c7874f117c3c804c9981f9ef4ecb75c045017fbe4cdd7d29c',
            '论文实验线/离线接入_v4/graph/frozen.py':'dec9760e86ab0f818d3ce699eff4f544d08b313ca06bd9a9ee73319339c9e830'}
    for name,value in deps.items(): digest(root/name,value)
    core={p:digest(area/p) for p in ['G5_5_v1/g55.py','G5_5_v1/semantic55.py','G5_5_v1/compact55.py','G5_4_v1/g54.py','G5_3_研究副本_r1/host.py','G5_3_研究副本_r1/impact.py']}
    return dict(v29=v29,v28=v28,manifests=sets,core=core,other_dependencies=deps,script_sha256=digest(Path(__file__).resolve()))
if __name__=='__main__':
    result=report()
    if len(sys.argv)>1:
        require(sys.argv[1:]==['--check'],sys.argv)
        require(result==json.loads((here/'00_origin.json').read_bytes()),'origin changed')
        print('PASS frozen origin')
    else:
        print(json.dumps(result,ensure_ascii=False,indent=2))
