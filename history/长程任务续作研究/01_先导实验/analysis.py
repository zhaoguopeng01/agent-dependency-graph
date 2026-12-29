"""Fixed primary comparison. Work at the source level, never stack repetitions."""
from runner import *
import numpy as np
import math, csv
from collections import defaultdict
ARMS=('A4','A5','E5','H5','F12')
def same(a,b):
    if type(a)!=type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(same(a[k],b[k]) for k in a)
    return a==b
def evaluate(path,res,expected):
    raw=decode(res['answer'])
    disk={k:read(path/(k+'.json')) for k in ['report','queue'] if (path/(k+'.json')).exists()}
    valid=same(raw,disk) and set(raw)==set(expected) and res['answer'].get('done_reason')=='stop'
    rp=same(disk.get('report'),expected['report'])
    qp=same(disk.get('queue'),expected['queue'])
    return int(valid and rp and qp),int(rp),int(qp),int(valid),raw
def units(response):
    return [response['answer'].get(m,0) or 0 for m in ('prompt_eval_count','eval_count')]+[response['elapsed']]
def extract(rep):
    gold=read(OUT/'gold.json');rows=[]
    for key,g in gold.items():
        root=RUNS/str(rep)/key;index=read(root/'index.json')
        select=read(root/'selector'/'response.json')
        assert read(root/'selector'/'request.json')==select_request(key,rep)
        hb=ranked(key,rep)[-1]
        choice,ok=choose(decode(select['answer']),hb)
        assert index['selected']==selections(choice,hb,g['focus']) and ok==index['selector_valid']
        for a in ARMS:
            ids=index['selected'][a]
            call=root/'calls'/index['outputs'][a]
            assert read(call/'request.json')==document_request(key,rep,ids)
            res=read(call/'response.json')
            score,rp,qp,valid,raw=evaluate(root/'deliveries'/a,res,g['expected'])
            expenses=np.array(units(res))
            if a in ['A4','A5','E5']:expenses+=units(select)
            rows.append(dict(rep=rep,key=key,project=g['project'],family=g['kind'],stage=g['stage'],arm=a,passed=score,
                report=rp,queue=qp,valid=valid,sel_ok=int(ok),kept_old=int(same(raw,g['original'])),focus=g['focus'],
                found=int(g['focus'] in ids),read_docs=' '.join(ids),input_tok=int(expenses[0]),output_tok=int(expenses[1]),
                wall_s=round(float(expenses[2]),3),target=compact(g['expected']),output=compact(raw)))
    return rows
def grouped(rows):
    d=defaultdict(dict)
    for x in rows:
        d[(x['project'],x['arm'])][x['stage']]=x
    return d
def count(rows,arm):
    r=[x for x in rows if x['arm']==arm]
    value=lambda stat,stage:sum(x[stat] for x in r if x['stage']==stage)
    both=sum(d[0]['passed']*d[1]['passed'] for d in grouped(r).values())
    return dict(checkpoints=len(r),both=both,hold=value('passed',0),change=value('passed',1),changed_recall=value('found',1),
        miss_with_failure=sum(x['stage']*(1-x['found'])*(1-x['passed']) for x in r),
        found_with_failure=sum(x['stage']*x['found']*(1-x['passed']) for x in r),
        kept_despite_change=value('kept_old',1),report_only=sum(x['report']*(1-x['queue']) for x in r),invalid=sum(1-x['valid'] for x in r),
        avg_input=round(np.mean([x['input_tok'] for x in r]),1),avg_output=round(np.mean([x['output_tok'] for x in r]),1),
        avg_s=round(np.mean([x['wall_s'] for x in r]),2),median_s=round(np.median([x['wall_s'] for x in r]),2),p95_s=round(np.percentile([x['wall_s'] for x in r],95),2))
def exact(w,l):
    n=w+l
    return min(1.,2*sum(math.comb(n,j) for j in range(min(w,l)+1))/2**n)
def paired(rows,first='E5',second='A5'):
    g=grouped(rows);ds=defaultdict(list)
    for project in sorted(set(x['project'] for x in rows)):
        def outcome(a):return g[(project,a)][0]['passed']*g[(project,a)][1]['passed']
        ds[g[(project,first)][0]['family']].append(outcome(first)-outcome(second))
    dif=sum(ds.values(),[]);w=dif.count(1);l=dif.count(-1)
    rng=np.random.default_rng(20261217)
    delta=sum(rng.choice(v,(20000,len(v))).sum(1) for k,v in sorted(ds.items()))/len(dif)
    return {'wins':w,'losses':l,'ties':len(dif)-w-l,'difference':sum(dif)/len(dif),'p_exact':exact(w,l),
            'stratified_percentiles_95':np.percentile(delta,[2.5,97.5]).tolist()}
def repeated(rows):
    return {(x['project'],x['family']) for x in rows if x['arm']=='A5' and x['stage'] and not x['found'] and not x['passed']}
def main():
    verify()
    records=[extract(0),extract(1)]
    stable_fail=sorted(repeated(records[0])&repeated(records[1]))
    tests=[paired(r) for r in records]
    report=dict(primary=tests[0],reorder=tests[1],repeated_miss_and_failure=stable_fail,
        stable_deficit=len(stable_fail)>=6 and len({f for u,f in stable_fail})>=2,
        improved=tests[0]['p_exact']<.05 and tests[0]['difference']>0 and tests[1]['difference']>0)
    for rep,rows in enumerate(records):
        report[str(rep)]={'arms':{a:count(rows,a) for a in ARMS},
            'families':{f:{a:count([x for x in rows if x['family']==f],a) for a in ARMS} for f in ('match','release','catalog')},
            'selector_valid':sum(r['sel_ok'] for r in rows if r['arm']=='A5')}
    write(OUT/'statistics.json',report)
    with (OUT/'predictions.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(records[0][0]))
        writer.writeheader();writer.writerows(records[0]+records[1])
    print(compact(tests));print('stable',len(stable_fail),'improved',report['improved'])
    for i in ['0','1']:
        for a,info in report[i]['arms'].items():print(i,a,info['both'],info['change'],info['hold'],info['invalid'])
if __name__=='__main__':main()
