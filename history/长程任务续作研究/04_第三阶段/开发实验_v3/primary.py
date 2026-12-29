"""Stage the exact original dependency graph with independent projects and paired B/M first.
The existing condition, prompt and evaluation implementations are imported unchanged.
"""
from lanes import *
from reading import brief,reader_prompt,MASK
from incident import inspect_technical
from concurrent.futures import as_completed
CORE=ROOT/'priority.lock.json'
PRIMARY=set(('I0','M1','B1','M2','B2','M3','B3'))
def plan_digest():
    return dict(lock=sha(LOCK.read_bytes()),lanes=sha(LANE.read_bytes()),revision=sha(REV.read_bytes()),
            files={name:sha((ROOT/name).read_bytes()) for name in ['主对照优先约定.md','primary.py','primary_release.py','support.py','cycling.py','primary_stats.py']})
def seal_priority():
    v=verify2()
    assert not list(MASK.glob('*/report.json'))
    assert not CORE.exists()
    tasks={};later={};existing={}
    with mutex('Q'),mutex('G'):
        for n in range(1,7):
            key=str(n);tasks[key]={};later[key]={};existing[key]={}
            for m in 'QG':
                old=v['schedule'][key][m]
                prefix=[t for t in old if (pathfor(m,*t)/'final.json').exists()]
                assert prefix==old[:len(prefix)]
                assert not any((pathfor(m,*t)/'state.json').exists() for t in old[len(prefix):])
                first=prefix+[t for t in old if t[1] in PRIMARY and t not in prefix]
                tail=[t for t in old if t not in first]
                assert len(first)+len(tail)==36
                assert [q for q in first if q[1] in PRIMARY]==[q for q in old if q[1] in PRIMARY]
                assert len([t for t in first if t[1] in PRIMARY])==14
                for j,(c,k) in enumerate(first+tail):
                    assert all([c,x] in (first+tail)[:j] for x in previous(k))
                tasks[key][m]=first;later[key][m]=tail
                existing[key][m]=[sha((pathfor(m,*t)/'final.json').read_bytes()) for t in prefix]
        put(CORE,dict(utc=utc(),signature=plan_digest(),schedule=tasks,deferred=later,existing=existing))
    print('primary',sha(CORE.read_bytes()),[sum(len(t[m]) for t in tasks.values()) for m in 'QG'])
def verify_plan(n):
    assert 1<=n<=6
    base=verify2();p=read(CORE)
    assert p['signature']==plan_digest()
    if n>1:
        last=read(QC/str(n-1)/'release.json')
        assert last['priority']==sha(CORE.read_bytes()) and last['next']==n and last['lock']==sha(LOCK.read_bytes())
    for m in 'QG':
        arr0=p['schedule'][str(n)][m];prior=p['existing'][str(n)][m]
        for (c,k),sig in zip(arr0,prior):assert sha((pathfor(m,c,k)/'final.json').read_bytes())==sig
        assert sorted(arr0+p['deferred'][str(n)][m])==sorted(base['schedule'][str(n)][m])
    return p
def check_stage(m,n,s,seq):
    assert s in ('initial','first','post')
    if s=='initial':seq=[v for v in seq if v[1]=='I0']
    if s=='first':seq=[v for v in seq if v[1] in ('I0','B1','M1')]
    rec=[replay(m,c,k) for c,k in seq]
    results={(r['case'],r['key']):r for r in rec}
    if s!='initial':
        for c in [f'S{n:02d}',f'T{n:02d}']:
            start=[r for (cc,k),r in results.items() if cc==c and k[-1]=='1']
            assert len(start)>=2
            for a in ('state','parents','common'):assert len({fmt(item[a]) for item in start})==1
            if s=='post':
                diag=[r for (cc,k),r in results.items() if cc==c and k in [a+'2' for a in [*DIAG,'F']]]
                if diag:
                    for a in ('state','parents','common'):assert len({fmt(item[a]) for item in diag})==1
                if (c,'C2') in results and (c,'D2') in results:assert results[c,'C2']['attached']==results[c,'D2']['attached']
    put(QC/str(n)/'priority'/f'{m}-{s}.json',rec)
    print(utc(),m,s,len(seq),'replay',sum(r['steps'] for r in rec),flush=True)
    return rec
def checked_gate(n,m,c,k,z):
    # An explicit unable after a valid final request is a real non-delivery, never a retry.
    if z['status']=='unable' and z['closing'] in ('cycle','reserve') and z['cost']['invalid']<2:
        q=QC/str(n)/'exceptions'/f'{m}_{c}_{k}.json'
        if not q.exists():
            d=inspect_technical(m,c,k)
            p=pathfor(m,c,k)/('step%03d'%z['steps'])
            assert read(p/'action.json')['action']['status']=='unable' and read(p/'progress.json')['closing']==z['closing']
            assert z['start']['pages']==z['pages_sent']
            put(q,dict(sha256=d['sha256'],time=utc(),action='操作逐步重放通过。合法选择无法交付，未补做，计失败并保留原稿和全部成本。批末单独列入复核。',verified=d))
    gate(n,m,c,k,z)
def worker_core(n,m,seq,signal):
    with mutex(m):
        try:
            final_first=max(i for i,(c,k) in enumerate(seq) if k in ('B1','M1'))
            for j,(c,k) in enumerate(seq):
                if signal.is_set():raise RuntimeError('joint integrity hold')
                p=pathfor(m,c,k)
                z=read(p/'final.json') if (p/'final.json').exists() else continued(m,c,k)
                checked_gate(n,m,c,k,z)
                if j==1:check_stage(m,n,'initial',seq)
                if j==final_first:check_stage(m,n,'first',seq)
            check_stage(m,n,'post',seq)
        except BaseException as e:
            if not (isinstance(e,RuntimeError) and str(e).startswith('checkpoint held for inspection')):signal.set()
            print(utc(),m,type(e).__name__,str(e)[-126:],flush=True)
            raise
def collect(n,seq):
    # The original reader pack construction with per-project checks against the actual, sealed run list.
    mapping=[];unique={}
    for code in [f'S{n:02d}',f'T{n:02d}']:
        for m in 'QG':
            finals=sorted((OUT/m/code).glob('*/final.json'))
            assert sorted(p.parent.name for p in finals)==sorted(k for c,k in seq[m] if c==code)
            for p in finals:
                z=read(p);k=z['key'];body=brief(z['work'],code)
                q,_=reader_prompt(code,body);stamp=sha('S3-masked-v1\n'+q)[:20]
                item=dict(stamp=stamp,domain=code[0],text=body)
                if stamp in unique:assert unique[stamp]==item
                unique[stamp]=item
                mapping.append(dict(model=m,code=code,key=k,i=int(k[-1]),stamp=stamp,original_sha=sha(p.read_bytes())))
    folder=MASK/str(n)
    put(folder/'index-private.json',mapping)
    put(folder/'pack.json',sorted(unique.values(),key=lambda v:sha('blind1'+v['stamp'])))
    print(utc(),'masked reading',len(mapping),len(unique),flush=True)
def study(n):
    plan=verify_plan(n);seq=plan['schedule'][str(n)]
    for m in 'QG':identity(m)
    print('preflight subscription usage',rates(),flush=True)
    signal=threading.Event()
    with ThreadPoolExecutor(2,thread_name_prefix='independent') as pool:
        todo=[pool.submit(worker_core,n,m,seq[m],signal) for m in 'QG']
        for future in as_completed(todo):future.result()
    for s in ('initial','first','post'):
        rec=[item for m in 'QG' for item in read(QC/str(n)/'priority'/f'{m}-{s}.json')]
        put(QC/str(n)/(s+'.json'),dict(batch=n,stage=s,priority=sha(CORE.read_bytes()),lock=sha(LOCK.read_bytes()),items=rec,
              counts=dict(roles=len(rec),calls=sum(t['steps'] for t in rec),invalid=sum(t['invalid'] for t in rec),status=dict(Counter(t['status'] for t in rec)))))
    collect(n,seq)
    def grade(m):
        with mutex(m):rate(n,m)
    parallel(grade)
    if not (MASK/str(n)/'report.json').exists():readcheck(n)
    print('complete',n,utc(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='seal':seal_priority()
    else:study(int(sys.argv[1]))
