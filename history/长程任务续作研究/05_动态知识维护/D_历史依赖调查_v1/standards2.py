"""Evaluation layer. Never imported by the ranker."""
from guard1 import *
from mailrank import *
B2=OUT/'batch2'
P2=ROOT/'protocols/02_检索与行动.md'
def seal1():
    manifest=json.loads((ROOT/'protocols/gate1.json').read_bytes())
    assert all(sha(ROOT/n)==x for n,x in manifest['sha'].items())
def valid(row,X):
    """Equivalent *status+scope* sources in each original subject, with all quoted copies preserved."""
    a=row['start'];d=row['decision'];j=X[d]['j']
    if row['core']not in ('earlier','previous'):return []
    eligible=[]
    for x in load(X[d]['project']):
        if x['j']>=j or x['thread']!=a:continue
        body=flat(x['body'].replace('>',''))
        if a in ('F22455','F22797','F22954','F23129'):
            ok=candset(body)==candset(X[a]['body'])and bool(candset(body))
        elif a=='F23165':ok='1.16.0rc1' in body and 'index.yaml' in body
        elif a=='M144089':ok='final release' in body and 'read only'in body
        elif a=='S37631':ok='TIME(n) WITHOUT TIME ZONE' in body
        elif a=='S37881':ok='4.0.x'in body and 'justification'in body.casefold() and 'dongjoon'in body.casefold()
        elif a=='S37963':ok='SPARK-51207'in body and any(q in body for q in ('ACCEPT_UNVALIDATED_CONSTRAINTS','asks Spark','optional'))
        else:raise ValueError(a)
        if ok:eligible.append(x['id'])
    assert eligible[-1]==row['required']
    return eligible
def cases():
    rows=readcsv(B1/'rounds.csv')
    gaps=[r for r in rows if r['core'] in ('previous','earlier')]
    controls=[]
    for p in P:
        selection=sorted((r for r in rows if r['project']==p and r['core']=='current'),key=lambda r:h(('audit-2025q1/'+r['start']).encode()))[:3]
        controls+=selection
    first={next(r['decision'] for r in group if r['project']==p)for p in P for group in (gaps,controls) if any(r['project']==p for r in group)}
    out={}
    for r in rows:
        k=r['decision']
        if k=='-':continue
        if k in first:batch=1
        elif r in gaps:batch=2
        elif r in controls or k=='M144388':batch=3
        else:batch=0
        out[k]=dict(batch=batch,**r)
    assert Counter(r['batch']for r in out.values())=={1:7,2:6,3:9,0:48}
    return out
def prefreeze():
    seal1()
    X=db();plan=cases()
    allvalid={k:valid(r,X) for k,r in plan.items()if r['core']in ('previous','earlier')}
    files=['mailrank.py','standards2.py','offline2.py','protocols/02_检索与行动.md','protocols/gate1.json']
    seal=dict(pins={n:sha(ROOT/n)for n in files},source={p:sha(OUT/(p+'.jsonl'))for p in P},allowed=allvalid,
              assignment={k:r['batch']for k,r in plan.items()},meter=t.count.__globals__['enc'].name)
    path=ROOT/'protocols/02.lock.json'
    if path.exists():assert json.loads(path.read_bytes())['freeze']==seal
    else:record(path,dict(utc=utc(),freeze=seal))
    print('LOCK',sha(path),'support sizes',[(k,len(s))for k,s in allvalid.items()])
    return plan,allvalid
