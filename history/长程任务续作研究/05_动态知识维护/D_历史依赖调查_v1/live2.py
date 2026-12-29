"""Batch-gated paired replay. Commands: prepare, first, run 1..3, check 1..3. No new model calls in check."""
from standards2 import *
from reader import DUTY,FORM,prompt,request,fingerprint,reviewable
import sys,time,random,itertools
from concurrent.futures import ThreadPoolExecutor,as_completed
LOCK2=ROOT/'protocols/02.reader.lock.json'
RUN2=B2/'sol'
def pins():
    return dict(inputs={str(n.relative_to(ROOT)):sha(n)for n in (
        P2,ROOT/'protocols/02.lock.json',ROOT/'protocols/02_行动验收.md',ROOT/'reader.py',ROOT/'live2.py',B2/'routes.json',B2/'retrieval.csv')},
       model=t.ident(),limits=[t.BUD,t.PACK,t.OUT])
def acquire_jobs():
    X=db();routes=json.loads((B2/'routes.json').read_bytes());plan=cases();jobs=[];seen={}
    for k,r in plan.items():
        if r['batch']==0:continue
        methods=routes[k]['methods']
        for arm in ('C','B','O'):
            prior=methods[arm]['sent'] if arm!='O'else ([r['required']]if r['required']else [])
            assert all(X[i]['project']==r['project'] and X[i]['ts']<X[k]['ts'] for i in prior)
            p=packet(X[k],[X[i] for i in prior])
            assert t.count(p)<=PACK
            if arm in ('B','C'):assert t.count(p)==methods[arm]['tokens']
            token=fingerprint(p)
            if token in seen:assert p==seen[token] and arm=='O'and not prior
            j=dict(batch=r['batch'],event=k,arm=arm,sha=token,prior=prior,packet=t.count(p),same=token in seen)
            seen[token]=p;jobs.append(j)
    assert len(jobs)==66 and len(seen)==53
    jobs.sort(key=lambda z:(z['batch'],h(('mix|'+z['sha']).encode()),z['arm']))
    return jobs,seen
def validate(prepare=False):
    prefreeze()
    jobs,data=acquire_jobs();spec=dict(config=pins(),jobs=jobs)
    if prepare:record(LOCK2,dict(spec=spec,utc=utc()))
    assert spec==g.read(LOCK2)['spec']
    print('ready',len(data),t.ident()['name'],sum(t.count(x) for x in data.values()),'package tokens',flush=True)
    return jobs,data
def home(q):return RUN2/q['event']/q['arm']
def once(q,data,live):
    folder=home(q);assert not q['same']
    if live:print('begin',q['event'],q['arm'],q['packet'],flush=True)
    a=reviewable(folder,data[q['sha']],live)
    if live:print('ok',q['event'],q['arm'],a['total'],a['usage']['wall'],'flags',a['over'],len(a['unknown']),a['no_result'],flush=True)
    assert a['req']==q['sha']
    return a
def audit(jobs,data,num,save):
    threads=[];totals=Counter();seen={}
    for n in range(1,num+1):
        logs=[]
        for j in jobs:
            if j['batch']!=n:continue
            if j['same']:
                assert j['sha']in seen
                r=seen[j['sha']]
            else:
                r=once(j,data,False);seen[j['sha']]=r
                u=r['usage'];assert u['thread']not in threads
                threads.append(u['thread']);assert not r['over'] and u['input']>0 and u['output']>0 and u['stop']=='stop'
                totals['actual']+=r['total']
            totals[j['arm']]+=r['total']
            logs.append(dict(event=j['event'],arm=j['arm'],same=j['same'],sha=j['sha'],answer=h(g.fmt(r).encode()),tokens=r['total'],
               dangling=r['unknown'],missing_result=r['no_result']))
        assert sum(not z['same'] for z in logs)=={1:17,2:18,3:18}[n]
        check=dict(phase=n,lock=sha(LOCK2),through_calls=len(threads),through_tokens=dict(totals),results=logs)
        path=B2/f'qa{n}.json'
        if save and n==num:record(path,check)
        assert json.loads(path.read_bytes())==check
        print('PASS',n,len(threads),dict(totals),[(r['event'],r['arm'])for r in logs if r['dangling'] or r['missing_result']],flush=True)
    return check
def go(args):
    op=args[0];assert op in ('prepare','first','run','check')
    jobs,data=validate(op=='prepare')
    if op=='prepare':
        print('first',[(j['event'],j['arm'])for j in jobs if j['batch']==1 and not j['same']])
        return
    n=int(args[1])if len(args)>1 else 1
    assert n in (1,2,3)
    if op=='check':return audit(jobs,data,n,True)
    if n>1:
        audit(jobs,data,n-1,False)
        assert (ROOT/f'protocols/02_检查{n-1}.md').exists()
    g.install()
    batch=[j for j in jobs if j['batch']==n and not j['same']]
    if op=='first':
        assert n==1
        return once(batch[0],data,True)
    assert (home(jobs[0])/'observed.json').exists()
    once(jobs[0],data,False)
    with ThreadPoolExecutor(max_workers=2)as pool:
        it=iter(batch);active={}
        while True:
            while len(active)<2:
                q=next(it,None)
                if q is None:break
                f=pool.submit(once,q,data,True);active[f]=q
            if not active:break
            f=next(as_completed(active));del active[f]
            x=f.result()
            if x['over']:raise RuntimeError('Budget exception, inspect')
    audit(jobs,data,n,True)
if __name__=='__main__':go(sys.argv[1:])
