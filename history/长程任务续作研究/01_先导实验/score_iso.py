"""Audit C3 request isolation and exact disk outputs, then compare within the same sources."""
from iso_agent import *
from analysis import paired,count,same
from diagnostics import rows_csv
from collections import Counter
from math import comb
def read_out(d,req):
    q=read(d/'request.json');r=read(d/'result.json')
    if q!=payload(req['messages'][0]['content'],model=DEFAULT_MODEL,effort=EFFORT,schema=req['format']):raise RuntimeError('Prompt or schema changed')
    a=r['audit'];u=r['usage']
    assert a['authentication']=='chatgpt' and a['isolated_dynamic_tools'] is True and a['per_call_ephemeral'] is True
    assert a['base_instructions']==a['developer_instructions']=='' and not a['inherited_sources']
    assert a['tools_requested']==0 and not (set(a['agent_items'])-{'userMessage','agentMessage','reasoning'})
    assert a['effort']==EFFORT and r['model']==DEFAULT_MODEL and a['local_transport_verified']
    assert a['binary_sha256']==read(APIROOT/'.audit/runtime.json')['sha256']
    assert len(q['messages'])==1 and q['messages'][0]['role']=='user'
    assert r['choices'][0]['finish_reason']=='stop'
    output=decode({'message':r['choices'][0]['message']})
    return output,(u['prompt_tokens'],u['completion_tokens'],a['elapsed_seconds'])
def score():
    cfg=plan();verify()
    assert hashfile(TARGET/'plan.json')=='cc649e80d58477acf9ee4191aaa8285287295faee07caf05a1ebdf4885f0e419'
    g=read(OUT/'gold.json');g2=read(OUT/'independent.json')['results']
    rows=[];costs={};hy=0;lo=0;ok=0;finished=0;secondary={}
    for batch in cfg['blocks']:
        if not all((TARGET/'run'/k/'index.json').exists() for k in batch):break
        finished+=1
        for k in batch:
            t=g[k];p=t['project'];d=TARGET/'run'/k;idx=read(d/'index.json')
            raw,s=read_out(d/'selector',select_request(k,0))
            costs[str(d/'selector')]=s;hybrid=ranked(k,0)[2]
            a,selok=choose(raw,hybrid);ok+=int(selok)
            hy+=int(set(a)==set(hybrid[:5]))
            lo+=int(set(a)==set(read(RUNS/'0'/k/'index.json')['selected']['A5']))
            assert selok==idx['valid'] and a==idx['sel']['A5']
            assert idx['sel']['E5']==(a if t['focus'] in a else a[:4]+[t['focus']])
            assert set(idx['sel']['F12'])==set(hybrid)
            assert (idx['mapping']['E5']==idx['mapping']['A5'])==(t['focus'] in a)
            for arm in ['A5','E5','F12']:
                codes=idx['sel'][arm]
                folder=d/'calls'/idx['mapping'][arm]
                out,e=read_out(folder,document_request(k,0,codes));costs[str(folder)]=e
                disk=d/'files'/arm
                stored={name:read(disk/(name+'.json')) for name in ('report','queue') if (disk/(name+'.json')).exists()}
                valid=same(out,stored) and set(out)=={'report','queue'}
                passed=int(valid and same(out,t['expected']))
                # Independent comparator against all 4 scalar fields using canonical serialization.
                assert int(json.dumps(out,sort_keys=True)==json.dumps(g2[k]['recomputed'],sort_keys=True))==passed
                secondary.setdefault(p,{}).setdefault(arm,[]).append(passed)
                tokens=e if arm=='F12' else tuple(x+y for x,y in zip(s,e))
                rows.append(dict(key=k,project=p,family=t['kind'],stage=t['stage'],arm=arm,passed=passed,
                    found=int(t['focus'] in codes),read_docs=' '.join(codes),valid=int(valid),sel_ok=int(selok),
                    report=int(same(out.get('report'),t['expected']['report'])),queue=int(same(out.get('queue'),t['expected']['queue'])),
                    kept_old=int(same(out,t['original'])),input_tok=tokens[0],output_tok=tokens[1],wall_s=tokens[2],
                    target=compact(t['expected']),output=compact(out)))
    if finished==0:raise RuntimeError('No complete block yet')
    summary=paired(rows)
    w=sum(min(s['E5'])>min(s['A5']) for s in secondary.values())
    l=sum(min(s['E5'])<min(s['A5']) for s in secondary.values())
    m=w+l
    assert w==summary['wins'] and l==summary['losses']
    assert sum(comb(m,j) for j in range(m+1) if abs(2*j-m)>=abs(w-l))/2**m==summary['p_exact']
    arms=('A5','E5','F12')
    data=dict(completed_blocks=finished,sources=3*finished,model=DEFAULT_MODEL,effort=EFFORT,selector_valid=ok,
         description='Supplemental same-case replay, not a new independent sample.',same_as_hybrid=hy,same_as_local=lo,
         physical_calls=len(costs),unique_prompt_tokens=sum(r[0] for r in costs.values()),unique_out_tokens=sum(r[1] for r in costs.values()),
         total_seconds=round(sum(r[2] for r in costs.values()),2),paired=summary,
         arms={a:count(rows,a) for a in arms},
         families={f:{a:count([x for x in rows if x['family']==f],a) for a in arms}for f in ['match','release','catalog']})
    write(TARGET/'summary.json',data);rows_csv(TARGET/'predictions.csv',rows)
    print('C3',finished,len(costs),ok,summary)
    for a,s in data['arms'].items():print(a,s)
if __name__=='__main__':score()
