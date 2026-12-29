"""Separate annotations and temporal evaluation. After validation, build targets before invoking archive."""
from cheap3 import *
from continue3 import *
from survey import candset,stable
from guard1 import sha
import csv,time
PART=B3/'b';SRC3=ROOT/'audit/new_independent'
LOCK=ROOT/'protocols/03b.evidence.json'
def evidence():
    sealed()
    assert g.read(ROOT/'protocols/03.lock.json')['utc']<min(x['time']for x in g.read(STAGE/'sources.json'))
    X=whole()
    rr=readcsv(SRC3/'rounds.csv')
    primary={r['start']:r for r in csv.DictReader((ROOT/'audit/new3.tsv').open(),delimiter='\t')}
    assert len(rr)==len(primary)==96 and set(r['start']for r in rr)==set(primary)
    assert set(x['id'] for p in P for x in series(p)if T0<=x['ts']<T1 and VOTE.search(x['subject']))=={r['id']for r in readcsv(SRC3/'subjects.csv') if T0<=X[r['id']]['ts']<T1}
    assert {x['id']for p in P for x in series(p)if T0<=x['ts']<T1 and opening(x)}==set(primary)-{'S38660'}|{'S38654'}
    for r in rr:
        x=primary[r['start']]
        assert x['decision']==r['decision'] and x['kind']==r['kind']
        assert r['status']==x['status']or x['start']=='F23864'
        if r['witness']:assert 0<dt_s(X[r['decision']],X[r['witness']])<=86400*30
    cfg={};proof={};rows=[];shadow=[]
    for r in rr:
        k=r['decision'];a=r['start']
        if k=='-':assert a=='F23864';continue
        assert k not in cfg and T0<=X[a]['ts']<T1 and X[a]['ts']<X[k]['ts']<T2
        prior=r['required'];eq=r['single_ids'].split();scope=r['scope'];core=r['core']
        tight=eq.copy()
        if k=='S38293':
            early=[x['id'] for x in series('spark')if x['thread']=='S38093'and x['ts']<X[k]['ts']and all(s in x['body'].lower()for s in ('geometry','geography'))]
            eq+=early;tight=early
        if k=='S38733':
            prior='S38705';core='earlier';scope='开发主线的月度预览试行，可调可停'
            eq=['S38692','S38697','S38698']+['S'+str(j)for j in range(38699,38706)];tight=eq[3:]
        source=primary[a]
        assert source['priority']==(prior or '-')or k in ('S38293','S38617')
        assert all(X[y]['project']==X[k]['project']and X[y]['ts']<X[k]['ts']for y in eq)
        if eq:
            assert max(eq,key=lambda y:X[y]['j'])==prior
            proof[k]=[[y]for y in eq]
        m=cfg[k]=dict(batch=0,core=core,project=r['project'],scope=scope,start=a,witness=r['witness'],oracle=[prior]if prior else [],tight=[[y]for y in tight])
        if r['kind']=='release'and r['project']=='airflow'and prior:
            orig=candset(X[a]['body'])
            assert orig and all(candset(X[y]['body'])==orig for y in eq)
            omit={'F23630':['snowflake','amazon'],'F23732':['cncf-kubernetes'],'F24075':['fab'],'F24338':['amazon','edge3']}.get(k,[])
            final={(p,stable(v)) for p,v in orig if p not in omit}
            actual=candset(X[r['witness']]['body'])
            if k=='F23975':
                assert actual=={('fab','2.2.0rc1')}and 'providers-fab/2.2.0 'in flat(X['F23982']['body'])
                actual={('fab','2.2.0')}
            assert final==actual and len(final)+len(omit)==len(orig)
            m['target']=[list(z)for z in sorted(final)]
        rows.append(dict(project=r['project'],start=a,decision=k,kind=r['kind'],status=r['status'],scope=scope,core=core,original=source['priority'],independent=r['core'],
            closest=prior,n_support=len(eq),prev_distance=X[k]['j']-X[prior]['j']if prior else '',
            hours=round(dt_s(X[prior],X[k])/3600,3)if prior else '',header=int(X[k]['thread']==X[prior]['thread'])if prior else '',followup=r['witness'],note=r['note']))
    assert len(cfg)==95 and len(proof)==18 and sum(len(r.get('target',[]))for r in cfg.values())==324
    for p in P:
        c=[k for k in cfg if cfg[k]['project']==p]
        groups=[[k for k in c if k in proof],sorted((k for k in c if k not in proof),key=lambda k:h(('audit-2025mjj/'+cfg[k]['start']).encode()))[:3]]
        for i,group in enumerate(groups):
            for j,k in enumerate(group):
                cfg[k]['batch']=1 if j==0 else i+2
    assert sum(bool(v['batch'])for v in cfg.values())==30
    record(PART/'tasks.json',cfg);record(PART/'support.json',proof)
    save_csv(PART/'rounds.csv',rows)
    files=[ROOT/'protocols/03.lock.json',ROOT/'protocols/03b_行动验收.md',ROOT/'audit/action_scope3.md',ROOT/'audit/new3.tsv',Path(__file__),ROOT/'cheap3.py',
          PART/'tasks.json',PART/'support.json',PART/'rounds.csv',*STAGE.glob('*.json*'),*(z for z in SRC3.iterdir()if z.suffix in ('.csv','.txt','.py','.json'))]
    pins={str(z.relative_to(ROOT)):sha(z)for z in files}
    if not LOCK.exists():record(LOCK,dict(utc=utc(),files=pins))
    assert g.read(LOCK)['files']==pins
    print('locked',Counter(r['core']for r in rows),Counter(r['batch']for r in cfg.values()),flush=True)
    return cfg,proof
def replay():
    plan,labels=evidence();table={};wall={}
    for p in P:
        t0=time.perf_counter();idx=Archive()
        for x in series(p):
            if x['id']in plan:
                assert len(idx.hist)==x['j']
                table[x['id']]=dict(position=x['j'],methods=standard(x,idx,idx.rank(x)))
            idx.add(x)
        wall[p]=round(time.perf_counter()-t0,4);print('done',p,wall[p],flush=True)
    assert set(table)==set(plan)
    record(PART/'routes.json',table)
    if not (PART/'timing.json').exists():record(PART/'timing.json',wall)
    analyze(table,plan,whole(),PART,labels)
if __name__=='__main__':(evidence if 'freeze'in sys.argv else replay)()
