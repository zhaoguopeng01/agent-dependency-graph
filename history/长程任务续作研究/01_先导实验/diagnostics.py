"""Descriptive checks, kept separate from the frozen primary analysis."""
from runner import *
from collections import defaultdict
import csv
import math,statistics as st
import numpy as np

SUP=DIR/'audit'
SUP.mkdir(exist_ok=True)
def rows_csv(p,rows):
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def indexing():
    verify()
    g=read(OUT/'gold.json')
    scores=[read(s) for s in (DIR/'scores').glob('*.json')]
    measure={'dimension':scores[0]['dim'],'index_tokens':sum(s['tokens'] for s in scores),
             'index_wall_s':sum(s['time_s'] for s in scores),'count':len(scores)}
    assert len(scores)==48 and len({r['model'] for r in scores})==1
    result=[]; ranks=[]
    for rep in (0,1):
        for k,d in g.items():
            bs=ranked(k,rep)
            item=dict(key=k,project=d['project'],family=d['kind'],rep=rep,stage=d['stage'],focal=d['focus'])
            for n,ordering in zip(('BM25','Dense','RRF'),bs):
                item[n]=1+ordering.index(d['focus'])
            ranks.append(item)
    for rep in (0,1):
        for f in ('match','release','catalog','all'):
            sample=[r for r in ranks if r['rep']==rep and r['stage']==1 and f in ('all',r['family'])]
            for n in ('BM25','Dense','RRF'):
                result.append(dict(run=rep,family=f,retriever=n,n=len(sample),
                    **{'hit_at_'+str(k):sum(r[n]<=k for r in sample) for k in range(1,13)}))
    rows_csv(SUP/'rank_per_checkpoint.csv',ranks)
    rows_csv(SUP/'recall_counts.csv',result)
    write(SUP/'index_cost.json',measure)
    print('indexed',measure)
    for r in result:
        if r['run']==0 and r['family']=='all':
            print(r['retriever'],[r['hit_at_'+str(k)] for k in (1,4,5,8,12)])
def extract_table():
    with (OUT/'predictions.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        for k in ('rep','stage','passed','report','queue','valid','sel_ok','kept_old','found','input_tok','output_tok'):
            r[k]=int(r[k])
        r['wall_s']=float(r['wall_s'])
    assert len(rows)==480
    return rows
def paired_id(rows):
    result={}
    for r in rows:
        k=(r['rep'],r['project'],r['stage'],r['arm'])
        assert k not in result
        result[k]=r
    return result
def additional():
    verify()
    gold=read(OUT/'gold.json')
    stats=read(OUT/'statistics.json')
    rows=extract_table();lookup=paired_id(rows)
    projects=sorted(set(r['project'] for r in rows))
    cases=[]; checks=[]; scoring=[];cost=[]
    for rep in (0,1):
        summary=[]
        pairs=[]
        for p in projects:
            data={a:[lookup[rep,p,i,a] for i in (0,1)] for a in ('A4','A5','E5','H5','F12')}
            passed={a:math.prod(x['passed'] for x in d) for a,d in data.items()}
            rel=data['A5'][1]
            focus=rel['focus']
            item=dict(run=rep,project=p,domain=rel['family'],src=gold[rel['key']]['parameters']['name'],**passed,
                    a5_hit=rel['found'],a5_hold=data['A5'][0]['passed'],a5_change=rel['passed'],
                    e5_hold=data['E5'][0]['passed'],e5_change=data['E5'][1]['passed'],a5_unchanged=rel['kept_old'],
                    delta=passed['E5']-passed['A5'])
            for typ in (0,1):
                b=data['A5'][typ];e=data['E5'][typ];z=data['A4'][typ]
                assert e['found']
                a=set(z['read_docs'].split());c=set(b['read_docs'].split());d=set(e['read_docs'].split())
                assert len(a)==4 and len(d)==len(c)==5 and a<c and a<d
                if b['found']:
                    assert c==d and b['output']==e['output']
                else:
                    assert (c&d)==a and d-c=={b['focus']}
                checks.append(dict(run=rep,project=p,family=rel['family'],stage=typ,case=b['key'],A5_focal=b['found'],
                        same_input=int(b['found']),A4=z['passed'],A5=b['passed'],E5=e['passed'],F12=data['F12'][typ]['passed'],
                        improvement=e['passed']-b['passed'],input_gap=e['input_tok']-b['input_tok'],
                        displaced=' '.join(sorted(c-d)),added=' '.join(sorted(d-c))))
            summary.append(item);cases.append(item)
        assert sum(s['delta']>0 for s in summary)==stats['primary' if not rep else 'reorder']['wins']
        for family in ['all','match','release','catalog']:
            rr=[r for r in summary if family in ('all',r['domain'])]
            # Sensitivity: omit a whole family, no additional primary tests.
            remain=[r for r in summary if r['domain']!=family]
            delta=[r['delta'] for r in remain]
            scoring.append(dict(run=rep,omitted=family if family!='all' else 'none',n=len(delta),
                  A5=sum(s['A5'] for s in remain),E5=sum(s['E5'] for s in remain),
                  wins=delta.count(1),losses=delta.count(-1),pp_change=round(100*st.mean(delta),2)))
        for a in ['A4','A5','E5','H5','F12']:
            part=[r for r in rows if r['arm']==a and r['rep']==rep]
            assert len(part)==48
            idx_cost=read(SUP/'index_cost.json')
            cost.append(dict(run=rep,arm=a,calls_per_task=2 if a[0] in ('A','E') else 1,
                    llm_tokens=sum(r['output_tok']+r['input_tok'] for r in part),
                    dense_tokens=idx_cost['index_tokens'] if a!='F12' else 0,
                    seconds=round(sum(r['wall_s'] for r in part),2),
                    seconds_index=round(idx_cost['index_wall_s'],2) if a!='F12' else 0,
                    # includes requests reused across arms; not additive across arms
                    correct_filesets=sum(r['passed'] for r in part)))
    combined=[]
    for p in projects:
        u,v=(next(c for c in cases if c['project']==p and c['run']==i) for i in (0,1))
        combined.append(dict(project=p,family=u['domain'],source=u['src'],A5_runs=str(u['A5'])+' / '+str(v['A5']),
            E5_runs=str(u['E5'])+' / '+str(v['E5']),F12_runs=str(u['F12'])+' / '+str(v['F12']),
            stable_miss=int(all(not (z['a5_hit'] or z['a5_change']) for z in (u,v))),
            stable_rescue=int(u['delta']==v['delta']==1),reversed=int(u['delta']*v['delta']==-1)))
    rows_csv(SUP/'per_source.csv',cases)
    rows_csv(SUP/'repetition.csv',combined)
    rows_csv(SUP/'intervention.csv',checks)
    rows_csv(SUP/'sensitivity.csv',scoring)
    rows_csv(SUP/'resource_cost.csv',cost)
    responses=[read(p) for p in RUNS.rglob('response.json')]
    output=dict(actual_unique_calls=len(responses),total_prompt_evals=sum(d['answer']['prompt_eval_count'] for d in responses),
             total_generation=sum(d['answer']['eval_count'] for d in responses),raw_llm_seconds=sum(d['elapsed'] for d in responses),
             total_cached_prompt=sum(d['answer'].get('prompt_eval_cached_count',0) or 0 for d in responses),
             model_names=list(set(d['answer']['model'] for d in responses)),
             finish_reasons=dict(Counter(d['answer'].get('done_reason') for d in responses)),
             transport_errors=len(list(RUNS.rglob('network_error*'))),seen_twice=sum(r['stable_miss'] for r in combined),
             recovered_twice=sum(r['stable_rescue'] for r in combined),
             complete_artifacts=len(list(RUNS.glob('*/*/deliveries/*/*.json'))),
             max_request=max(d['answer']['prompt_eval_count'] for d in responses))
    write(SUP/'resource_actual.json',output)
    print(output)
    for i in (0,1):
        for typ in (0,1):
            rr=[x for x in checks if x['stage']==typ and x['run']==i]
            print('run,stage',i,typ,'replaced',sum(1-x['same_input'] for x in rr),'rescued',sum(x['improvement']>0 for x in rr),
                  'harmed',sum(x['improvement']<0 for x in rr),'max |delta tok|',max(abs(x['input_gap']) for x in rr))
if __name__=='__main__':
    indexing()
    if '--index' not in sys.argv:additional()

