"""Two independent workers within one fixed batch. Original model and read/grade calls unchanged."""
from dispatch import *
import threading
from concurrent.futures import as_completed
LANE=ROOT/'lanes.lock.json'
def signature():
    return dict(original=sha(LOCK.read_bytes()),revision=sha(REV.read_bytes()),runner=sha(Path(__file__).read_bytes()),
                memo=sha((ROOT/'并行运行说明.md').read_bytes()),start=1)
def prepare_lanes(n,models):
    assert 1<=n<=6 and set(models)<=set('QG') and len(set(models))==len(models)
    lk=verify2();assert read(LANE)['signature']==signature()
    if n>1:
        last=read(QC/str(n-1)/'release.json')
        assert last['lock']==sha(LOCK.read_bytes()) and last['next']==n
    for m in models:identity(m)
    if 'G' in models:print('preflight subscription usage',rates(),flush=True)
    return lk
def lane_audit(lk,n,m,cap):
    # Reconstruct the visible archive and every response on one model without consulting results of the other.
    seq=lk['schedule'][str(n)][m]
    items={(c,k):replay(m,c,k) for c,k in seq[:cap]}
    for c in [f'S{n:02d}',f'T{n:02d}']:
        if cap>=10:
            for key in ['common','state','parents']:
                assert len({fmt(items[c,a+'1'][key]) for a in MAIN})==1
        if cap==36:
            for key in ['common','state','parents']:
                assert len({fmt(items[c,a+'2'][key]) for a in [*DIAG,'F']})==1
            assert items[c,'C2']['attached']==items[c,'D2']['attached']
    x=dict(n=n,m=m,cap=cap,sha256=sha(fmt(list(items.values()))),calls=sum(y['steps'] for y in items.values()),
           aborts=sum(y['status']!='done' for y in items.values()),identity=signature())
    put(QC/str(n)/'lanes'/f'{m}-{cap}.json',x)
    print(utc(),'replayed model',m,cap,'of 36',x['calls'],'requests',flush=True)
def worker(lk,n,m,signal,bridge1=False):
    seq=lk['schedule'][str(n)][m]
    with mutex(m):
        try:
            for j,(c,k) in enumerate(seq,1):
                if signal.is_set():raise RuntimeError('cross-worker integrity stop')
                if bridge1:
                    assert n==1 and m=='G'
                    # Transitional helper for the existing outer dispatcher. Avoid claiming a file the dispatcher will need shortly.
                    if (QC/'1/first.json').exists() or sum((pathfor('Q',y,h)/'final.json').exists() for y,h in lk['schedule']['1']['Q'][:10])>=8:
                        print('ending bridge before joint checkpoint',flush=True)
                        return
                dest=pathfor(m,c,k)/'final.json'
                z=read(dest) if dest.exists() else continued(m,c,k)
                gate(n,m,c,k,z)
                if j in [2,10,36]:lane_audit(lk,n,m,j)
        except BaseException as e:
            if not (isinstance(e,RuntimeError) and str(e).startswith('checkpoint held for inspection')):
                signal.set()
            print(utc(),m,type(e).__name__,str(e)[-145:],flush=True)
            raise
def stitch(n):
    lk=verify2()
    for m in 'QG':
        for cap in (2,10,36):lane_audit(lk,n,m,cap)
    for stage in ('initial','first','post'):qc(n,stage)
def main(n,action):
    assert action in ['all','bridge','join','verify']
    if action=='verify':return stitch(n)
    models='G' if action=='bridge' else 'QG'
    lk=prepare_lanes(n,models)
    if action=='bridge':
        assert n==1 and all((pathfor('G',c,k)/'final.json').exists() for c,k in lk['schedule']['1']['G'][:10])
        return worker(lk,n,'G',threading.Event(),True)
    if action=='all':
        signal=threading.Event()
        with ThreadPoolExecutor(2,thread_name_prefix='subject') as pool:
            threads=[pool.submit(worker,lk,n,m,signal) for m in 'QG']
            for task in as_completed(threads):task.result()
    stitch(n)
    run(n,'evaluate','QG')
if __name__=='__main__':
    if sys.argv[1]=='seal':
        verify2();put(LANE,dict(signature=signature(),utc=utc()));print('workers',sha(LANE.read_bytes()))
    else:main(int(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'all')
