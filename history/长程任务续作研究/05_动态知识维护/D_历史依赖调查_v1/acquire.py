"""Acquire raw public Apache developer archives. Offline unless --fetch."""
from pathlib import Path
import sys, hashlib, json, datetime as dt, time, concurrent.futures as cf
from urllib.request import Request, urlopen
ROOT=Path(__file__).resolve().parent
SRC=ROOT/'sources'
P=('airflow','arrow','maven','spark')
MONTHS=('2024-12','2025-01','2025-02','2025-03','2025-04')
def h(x): return hashlib.sha256(x).hexdigest()
def utc():return dt.datetime.now(dt.timezone.utc).isoformat()
def freeze(file, data):
    if file.exists():
        assert file.read_bytes()==data, file
    else:
        file.parent.mkdir(exist_ok=True,parents=True)
        with file.open('xb') as out:out.write(data)
def record(file,obj):freeze(file,(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode())
def one(p,d,fetch):
    path=SRC/f'{p}_{d}.mbox'; md=path.with_suffix('.json')
    url=f'https://lists.apache.org/api/mbox.lua?list=dev@{p}.apache.org&date={d}'
    if not path.exists():
        assert fetch
        for ix in range(4):
            try:
                with urlopen(Request(url,headers={'User-Agent':'Archive-research/1.0 (public history; offline audit)'}),timeout=110) as r:
                    a=r.read(240*1024**2)
                    if not (a.startswith(b'From ') and len(a)<240*1024**2):raise ValueError([len(a),a[:32]])
                    info=dict(url=url,time=utc(),bytes=len(a),sha256=h(a),etag=r.headers.get('etag'))
                freeze(path,a);record(md,info);break
            except Exception as e:
                print('retry',p,d,ix,type(e).__name__,str(e)[:75],flush=True)
                if ix==3:raise
                time.sleep(7*(ix+1))
    a=path.read_bytes();m=json.loads(md.read_text())
    assert m['url']==url and m['sha256']==h(a) and m['bytes']==len(a)
    print(p,d,len(a),a.count(b'\nFrom ')+1,flush=True)
    return m
if __name__=='__main__':
    assert sys.argv[1:] in [[],['--fetch']]
    if '--fetch' in sys.argv:
        pr=ROOT/'protocols'/'01_调查范围.md';receipt=pr.with_suffix('.lock.json')
        if not receipt.exists():record(receipt,dict(time=utc(),protocol=h(pr.read_bytes()),program=h(Path(__file__).read_bytes())))
        assert json.loads(receipt.read_text())['protocol']==h(pr.read_bytes())
    with cf.ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(one,p,d,'--fetch' in sys.argv) for p in P for d in MONTHS]
        res=[j.result() for j in jobs]
    record(SRC/'manifest.json',res)
