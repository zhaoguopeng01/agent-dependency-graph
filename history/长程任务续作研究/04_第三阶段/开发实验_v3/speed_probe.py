"""Independent local concurrency microbenchmark. No study files or scores enter a query. Existing service only."""
from control import *
from time import monotonic
import threading
BASE=ROOT/'technical'/'parallel'
SC=obj(first=STR,mid=STR,last=STR)
def fixed(k):
    raw=[sha(f'CONC|{k}|{j}')[:11] for j in range(270)]
    t='作业 '+sha('bench'+str(k))[:10]+'。抄出下表行 1、135、270 的代码。分别放在 first、mid、last，只要原代码。\\n'.replace('\\n','\n')+'\n'.join(str(i+1)+'\t'+v for i,v in enumerate(raw))
    return t,dict(first=raw[0],mid=raw[134],last=raw[-1])
def test(k,barrier):
    prompt,truth=fixed(k)
    req=request('Q',prompt,SC,4096)
    if barrier:barrier.wait()
    t=monotonic();v=local('chat',req,timeout=420);end=monotonic()
    body,bill=unwrap('Q',v)
    try:ok=json.loads(body)==truth
    except ValueError:ok=False
    a=dict(index=k,seconds=end-t,load=v['load_duration']/1e9,prefill=v['prompt_eval_duration']/1e9,output_time=v['eval_duration']/1e9,bill=bill,ok=ok)
    put(BASE/f'request{k}.json',dict(utc=utc(),q=req,got=v,record=a))
    return a
def bench():
    identity('Q')
    assert not list(BASE.glob('request*.json')) and not (BASE/'result.json').exists()
    # Identical length and format, independent code strings and unique prefixes. Counterbalance order.
    groups=[]
    for mode in ('serial','parallel','parallel','serial'):
        k=2*len(groups);t=monotonic()
        if mode=='serial':r=[test(k,None),test(k+1,None)]
        else:
            with ThreadPoolExecutor(max_workers=2) as pool:
                b=threading.Barrier(2);f=[pool.submit(test,j,b) for j in [k,k+1]];r=[a.result() for a in f]
        obj0=dict(mode=mode,elapsed=monotonic()-t,records=r)
        print(mode,round(obj0['elapsed'],2),[round(v['seconds'],2) for v in r],[v['ok'] for v in r],flush=True)
        groups.append(obj0)
    a=sum(g['elapsed'] for g in groups if g['mode']=='serial');b=sum(g['elapsed'] for g in groups if g['mode']=='parallel')
    ans=dict(groups=groups,throughput_factor=a/b,latency_factor=sum(x['seconds'] for g in groups if g['mode']=='parallel' for x in g['records'])/a,
         passed=sum(x['ok'] for g in groups for x in g['records']),server=identity('Q'))
    print('throughput',round(ans['throughput_factor'],3),'response latency',round(ans['latency_factor'],3),'valid',ans['passed'],flush=True)
    put(BASE/'result.json',ans)
if __name__=='__main__':
    with mutex('Q'):bench()
