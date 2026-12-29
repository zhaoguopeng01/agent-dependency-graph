"""Evaluate C2 on its own, and verify all prompts, quotas and raw outputs."""
from runner import DIR, OUT, RUNS, choose, compact, decode, document_request, hashfile, ranked, read, select_request, verify, write
import json
BASE=DIR/'gpt_agent'
ARM=('A5','E5','F12')
MODEL='gpt-6.2-sol'
EFFORT='medium'
from analysis import same,paired,count,exact
from diagnostics import rows_csv
from collections import Counter
import math
def validate(d,req):
    q=read(d/'request.json');res=read(d/'result.json')
    assert q['prompt']==req['messages'][0]['content'] and q['schema']==req['format']
    assert (q['model'],q['reasoning'])==(MODEL,EFFORT)
    assert res['returncode']==0 and not res['tools_observed'] and res['auth']=='ChatGPT'
    assert len(res['usage'])==1 and 'turn.completed' in res['event_types']
    return decode({'message':{'content':res['answer']}}),res
def score():
    verify()
    plan=read(BASE/'plan.json')
    assert plan['model']==MODEL and plan['effort']==EFFORT
    assert hashfile(BASE/'plan.json')=='944422ec4e6362a81a565cce83bed640b2ee642d29855f51a49f37fac7eda1b9'
    g=read(OUT/'gold.json')
    rows=[];qtotal=Counter();times=[];match_hybrid=0;match_local=0;valid_select=0;discord=[];direct={}
    completed=0
    for cases in plan['blocks']:
        if not all((BASE/'run'/key/'index.json').is_file() for key in cases):break
        completed+=1
        for k in cases:
            x=g[k];d=BASE/'run'/k;r=read(d/'index.json')
            raw,s=validate(d/'selector',select_request(k,0))
            hybrid=ranked(k,0)[-1]
            selected,ok=choose(raw,hybrid);assert ok==r['valid'] and selected==r['sel']['A5']
            if ok:valid_select+=1
            match_hybrid+=int(set(selected)==set(hybrid[:5]))
            match_local+=int(set(selected)==set(read(RUNS/'0'/k/'index.json')['selected']['A5']))
            assert r['sel']['E5']==(selected if x['focus'] in selected else selected[:4]+[x['focus']])
            assert len(set(r['sel']['F12']))==12
            assert (r['mapping']['A5']==r['mapping']['E5'])==(x['focus'] in selected)
            for arm in ARM:
                ids=r['sel'][arm];req=document_request(k,0,ids)
                sub=d/'calls'/r['mapping'][arm]
                out,res=validate(sub,req)
                files=d/'files'/arm
                disk={f:read(files/(f+'.json')) for f in ('report','queue') if (files/(f+'.json')).exists()}
                valid=same(out,disk) and set(out)=={'report','queue'}
                passed=int(valid and same(out,x['expected']))
                # Compare independently to the other verifier's target and raw JSON.
                target=read(OUT/'independent.json')['results'][k]['recomputed']
                try:value=json.loads(res['answer'])
                except Exception:value=None
                assert int(json.dumps(value,sort_keys=True)==json.dumps(target,sort_keys=True))==passed
                direct.setdefault(x['project'],{}).setdefault(arm,[]).append(passed)
                util=Counter(res['usage'][0]);duration=res['elapsed']
                if arm!='F12':
                    util.update(s['usage'][0]);duration+=s['elapsed']
                rows.append(dict(key=k,project=x['project'],family=x['kind'],stage=x['stage'],arm=arm,
                         read_docs=' '.join(ids),found=int(x['focus'] in ids),selector_valid=int(ok),
                         passed=passed,report=int(same(out.get('report'),target['report'])),
                         queue=int(same(out.get('queue'),target['queue'])),kept_old=int(same(out,x['original'])),
                         valid=int(valid),input_tok=util['input_tokens'],output_tok=util['output_tokens'],wall_s=duration,
                         output=compact(out),target=compact(target)))
    if not rows:raise RuntimeError('no full blocks')
    for file in (BASE/'run').rglob('result.json'):
        r=read(file);times.append(r['elapsed'])
        if r['usage']:qtotal.update(r['usage'][0])
    paired_result=paired(rows)
    wins=sum(min(c['E5'])>min(c['A5']) for c in direct.values())
    losses=sum(min(c['E5'])<min(c['A5']) for c in direct.values())
    m=wins+losses
    assert (wins,losses)==(paired_result['wins'],paired_result['losses'])
    assert sum(math.comb(m,j) for j in range(m+1) if abs(2*j-m)>=abs(wins-losses))/(2**m)==paired_result['p_exact']
    rep=dict(status='descriptive only, same S1 sources',completed_blocks=completed,
        source_count=len(direct),model_requested=MODEL,effort_requested=EFFORT,
        delivered_identical_to_hybrid_selection=match_hybrid,selected_same_set_as_local=match_local,selector_valid=valid_select,
        physical_calls=len(times),sum_elapsed_s=sum(times),usage=qtotal,paired=paired_result,
        arms={a:count(rows,a) for a in ARM},
        families={f:{a:count([r for r in rows if r['family']==f],a) for a in ARM} for f in ('match','release','catalog')})
    allfail=[(r['project'],r['stage'],r['arm']) for r in rows if r['arm']!='A5' and not r['passed']]
    write(BASE/'summary.json',rep);rows_csv(BASE/'predictions.csv',rows)
    print('blocks',completed,'actual calls',len(times),'selection OK',valid_select,'same hybrid',match_hybrid,'same local',match_local)
    print(paired_result)
    print('other failed',allfail)
    for a,s in rep['arms'].items():print(a,s)
if __name__=='__main__':score()
