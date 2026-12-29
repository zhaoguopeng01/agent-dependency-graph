"""P1c. Controlled repeated histories. Frozen before any experimental prediction."""
from g3 import P,m,g,network,originals,blank
import experiment as old_experiment
import os,sys,json,copy,random,concurrent.futures,time
from pathlib import Path
RUN=P/'runs'
METHODS=['G2','B3','G3','R']
DIAG=['G2x','G3x']
SEED=78303
def sha(p):return g.sha(p.read_bytes())
def data(b):
    return g.read(P/'data'/('one.json' if b==1 else 'two.json'))
def files():
    assert old_experiment.fingerprint()==g.read(m.HERE/'lock.json')['settings']
    names=['g3.py','runner.py','plan.md','grade.md','audit.py','data/one.json','data/two.json','regression.py','precheck.json']
    return dict(pins={name:sha(P/name) for name in names},prior=sha(m.HERE/'lock.json'),model=g.identity(),seed=SEED)
def task(c,i):
    v=copy.deepcopy((c['prefix']+c['forks'])[i])
    if i:
        # A read-only record of the previous commission is made available to EVERY arm.
        n=min(2,i)
        v['docs'].insert(0,dict(id='T'+str(n),role='工作指示',file=f'第{n}期委托存档',text='以下是当时收到的委托原文。\n'+c['prefix'][n-1]['goal']))
    return v

def lock():
    assert not RUN.exists()
    pairs=set()
    for b in [1,2]:
        assert len(data(b))==3
        for c in data(b):
            assert c['id'].isalnum() and c['id'] not in pairs
            pairs.add(c['id'])
            assert len(c['prefix'])==len(c['forks'])==2 and len(c['gold'])==4
            assert c['forks'][0]!=c['forks'][1]
            for i in range(4):
                t=task(c,i)
                assert set(t)=={'scope','goal','docs'}
                for v in t['docs']:assert set(v)=={'id','file','text','role'}
                chain=([0,1]+[i] if i>=2 else list(range(i+1)))
                allids=[d['id'] for j in chain for d in task(c,j)['docs']]
                assert len(allids)==len(set(allids)),(c['id'],i,allids)
                ref=c['gold'][i]
                assert ref['action'] in ('GO','HOLD','PARTIAL') and ref['evidence']
                assert all(set(eq)<=set(allids) for eq in ref['evidence'])
    g.put(P/'lock.json',dict(settings=files(),utc=g.utc()))
    print('frozen',sha(P/'lock.json'))
def invoker(d,live,charges):
    def call(name,prompt,schema):
        path=d/name
        already=(path/'usage.json').exists()
        raw,bill=g.isolated(prompt,schema,path,not live or already)
        charges.append(dict(part=name,**bill))
        return json.loads(raw)
    return call

def record(folder,arm,tt,prev,live,attached=None):
    charges=[]
    ask=invoker(folder,live,charges)
    if arm in DIAG:
        assert attached is not None
        st=blank(attached)
        assert st['packet']==dict(attached['packet'],note='')
    elif arm=='R':st=originals(tt,prev)
    elif arm=='G3':st=network(tt,prev,ask)
    else:st=m.maintain(arm,tt,prev,ask)
    decision=m.deliver(st,ask)
    total=sum(z['input']+z['output'] for z in charges)
    r=dict(arm=arm,task=g.sha(g.fmt(tt)),prev=g.sha(g.fmt(prev)),state=st,answer=decision,
           attached=g.sha(g.fmt(attached)) if attached else None,bills=charges,total=total,
           exceeded=total>128000)
    # Only JSON-serializable state is passed to the next period.
    record=json.loads(g.fmt(r))
    if live:g.put(folder/'out.json',record)
    assert g.read(folder/'out.json')==record
    print(*folder.parts[-3:],total,flush=True)
    return record

def run(which,live):
    assert files()==g.read(P/'lock.json')['settings']
    assert which in ('a','b','c')
    if which!='a':
        prev='a' if which=='b' else 'b'
        check=g.read(P/f'approved_{prev}.json')
        assert check['lock']==sha(P/'lock.json') and check['verified']==sha(P/f'audit_{prev}.json') and check['ok']
        assert all(sha(P/k)==v for k,v in check['files'].items())
    if live:g.install()
    cases=subset(which)
    # Independent jobs per history and method. All method outputs for the first two
    # stages must be immutable before each updated fork can be read by that method.
    rng=random.Random(SEED+ord(which))
    def prefix(job):
        c,arm=job
        prev=None
        for i in [0,1]:
            prev=record(RUN/c['id']/arm/str(i),arm,task(c,i),prev,live)['state']
    def branch(job):
        c,arm,i=job
        prev=g.read(RUN/c['id']/arm/'1/out.json')['state']
        v=record(RUN/c['id']/arm/str(i),arm,task(c,i),prev,live)
        if arm in ('G2','G3'):
            record(RUN/c['id']/(arm+'x')/str(i),arm+'x',task(c,i),None,live,v['state'])
    def apply(fn,jobs):
        rng.shuffle(jobs)
        with concurrent.futures.ThreadPoolExecutor(max_workers=6 if live else 1)as pool:
            fs=[pool.submit(fn,j) for j in jobs]
            try:
                for f in concurrent.futures.as_completed(fs):f.result()
            except BaseException:
                for f in fs:f.cancel()
                raise
    apply(prefix,[(c,arm)for c in cases for arm in METHODS])
    apply(branch,[(c,arm,i)for c in cases for arm in METHODS for i in (2,3)])

def subset(which):return data(1)[:1] if which=='a' else data(1)[1:] if which=='b' else data(2)
if __name__=='__main__':
    assert __debug__
    mode=sys.argv[1]
    if mode=='lock':lock()
    else:
        assert mode in ('live','replay')
        run(sys.argv[2],mode=='live')
