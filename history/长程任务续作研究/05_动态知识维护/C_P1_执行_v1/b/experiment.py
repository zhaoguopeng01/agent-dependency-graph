"""Frozen P1b execution. One common starting checkpoint per pair and method, isolated branches."""
from methods import *
import random,concurrent.futures,traceback,os
P=HERE
BASE=P/'data'
RUN=P/'results'
METHODS=('G0','B3','G2','SG')
seed=721044
def sha(p):return g.sha(p.read_bytes())
def fingerprint():
    files=[P/n for n in ('experiment.py','methods.py','sg.py','protocol.md','score.py','preflight/qualified/usage.json')]
    files+=list(BASE.glob('*.json'))
    files+=[P.parent/'a'/n for n in ('graph.py','accepted.json','v2.json')]
    files+=[g.ROOT/n for n in ('network_fixed.py','resolve.py','model.py','materials.py')]
    files+=[g.ROOT.parent/'B_第三批_执行_v1'/n for n in ('trial3.py','connect.py')]
    files+=[g.bridge.ROOT/'bridge.py',g.bridge.API/'gpt_api.py',g.bridge.API/'isolated_client.py']
    return dict(files={os.path.relpath(p,P):sha(p) for p in files},client=g.identity(),seed=seed)
def lock():
    assert not (P/'lock.json').exists() and not RUN.exists()
    assert g.read(P.parent/'a/accepted.json')['status']=='passed'
    assert not g.read(P.parent/'a/v2.json')['suite']['errors']
    data=g.read(BASE/'inputs.json')
    assert len(data)==len({v['pair'] for v in data})==12
    assert sorted((v['batch'],v['family']) for v in data)==[(i,j) for i in (1,2)for j in range(1,7)]
    for v in data:
        assert len(v['branches'])==2 and v['branches'][0]!=v['branches'][1]
        for t in [v['base']]+v['branches']:
            assert set(t)=={'goal','docs','scope'}
            assert len({x['file'] for x in t['docs']})==len(t['docs'])
            assert all(set(x)=={'id','file','text','role'} for x in t['docs'])
            assert all(x['role']!='本期指令' for x in t['docs'])
        for z in v['branches']:
            ids=[d['id']for d in v['base']['docs']+z['docs']]
            assert len(ids)==len(set(ids))
    g.put(P/'lock.json',dict(time=g.utc(),settings=fingerprint()))
    print('pinned',sha(P/'lock.json'))

def execute(folder,method,task,old,live):
    # Independent RPC thread per invocation. The model never receives its folder or evaluator files.
    bills=[]
    def call(name,prompt,schema):
        step=folder/name
        if live and (step/'usage.json').exists():
            raw,bill=g.isolated(prompt,schema,step,True)
        else:raw,bill=g.isolated(prompt,schema,step,not live)
        bills.append(bill)
        return json.loads(raw)
    status='ok';state=decision=None
    try:
        state=maintain(method,task,old,call)
        decision=deliver(state,call)
    except (ValueError,AssertionError,KeyError,IndexError,TypeError) as e:
        # Catch only after the transport succeeded, never hide missing records or a replay failure.
        if not bills or (not live and (folder/'out.json').exists() and g.read(folder/'out.json')['status']=='ok'):raise
        status='invalid:'+type(e).__name__+':'+str(e)[:350]
    tokens=sum(u['input']+u['output'] for u in bills)
    if tokens>128000:status='budget'
    res=dict(status=status,state=state,decision=decision,total=tokens,
             old=g.sha(g.fmt(old)),task=g.sha(g.fmt(task)),usage=bills)
    if live:g.put(folder/'out.json',res)
    assert g.read(folder/'out.json')==json.loads(g.fmt(res))
    return res

def driver(batch,live,section='all'):
    assert __debug__ and g.read(P/'lock.json')['settings']==fingerprint()
    if batch==2:
        assert g.read(P/'review1.json')['pass'] and g.read(P/'review1.json')['lock']==sha(P/'lock.json')
        assert g.read(P/'review1.json')['audit']==sha(P/'audit1.json')
    if live:g.install()
    cases=[v for v in g.read(BASE/'inputs.json') if v['batch']==batch]
    if section=='first':cases=cases[:1]
    if section=='rest':
        assert (P/'smoke_accepted.json').exists()
        cases=cases[1:]
    jobs=[(v,m) for v in cases for m in METHODS]
    rng=random.Random(seed+batch);rng.shuffle(jobs)
    def process(job):
        case,m=job;name=case['pair']
        parent=RUN/name/m
        base=execute(parent/'0',m,case['base'],None,live)
        # All child outcomes are generated from the SAME starting state, never from a sibling.
        old=base['state'] if base['status']=='ok' else None
        def progress(i,r):
            print(name,m,i,r['status'],r['total'],flush=True)
        progress(0,base)
        if old is None:raise RuntimeError('Review failed initial checkpoint '+name+' '+m)
        order=[1,2] if int(g.sha(str(seed)+name+m)[:4],16)%2 else [2,1]
        for idx in order:
            r=execute(parent/str(idx),m,case['branches'][idx-1],copy.deepcopy(old),live)
            progress(idx,r)
    # Separate project CLI processes, single-threaded per method. No shared model histories.
    with concurrent.futures.ThreadPoolExecutor(max_workers=6 if live else 1) as service:
        fs=[service.submit(process,j) for j in jobs]
        try:
            for f in concurrent.futures.as_completed(fs):f.result()
        except BaseException:
            for f in fs:f.cancel()
            raise
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':lock()
    else:
        assert mode in ('run','replay')
        driver(int(sys.argv[2]),mode=='run',sys.argv[3] if len(sys.argv)>3 else 'all')
