"""Paired reports only. All monetary values use the responses usage, no secrets."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit import ROOT,record,validate,spend,bills,manifest,sha,MODEL,CAP
from pathlib import Path
from statistics import median
import sys,json
def report(labels):
    arms={}
    for arm in 'ad':
        runs=[validate(label+'_'+arm) for label in labels]
        outs={k:sum(r[k] for r in runs) for k in ('calls','inputs','cached','outputs','reasoning','cost','g_file_reads','g_ms','observe_ms','g_commits','api_ms')}
        outs['cost']=round(outs['cost'],9)
        outs['usd_no_cache']=round((outs['inputs']*.75+outs['outputs']*4.5)/1e6,9)
        outs['together']=outs['inputs']+outs['outputs']
        for k in ('business_correct','both_correct','refs_correct','expected','repeated_wrong_output','missed_change','harmful_change'):
            outs[k]=sum(r['summary'][k] for r in runs)
        outs['read_calls']=sum(len(x['reads']) for x in runs)
        outs['all_files']=0
        outs['direct']=sum(len(x['submitted_without_fresh_read']) for x in runs)
        outs['decision_tokens']=0;outs['status_by_period']=[]
        latencies=[]
        for label in labels:
            r=record(label+'_'+arm)
            outs['all_files']+=sum(x['tool']=='read_public' and x['args']['files']==[] for x in r['actions'])
            for x,v in zip(r['actions'],r['requests']):
                if x['tool']=='submit_revision':
                    outs['status_by_period'].append([label,v['phase'],x['args']['action'],x['args']['songCount']])
                    outs['decision_tokens']+=v['usage']['total_tokens']
            latencies.extend((h['done']-h['t'])/1e6 for h in r['feed'])
        outs['observer_median_ms']=median(latencies) if latencies else None
        arms[arm]=outs
    return arms
def verify():
    for p in ['first_gate.sha256','design.sha256','second_gate.sha256','repeat_plan.sha256','repair_gate.sha256']:
        manifest(ROOT/p)
    for k in ['pre1_a','pre1_d','pre2_d']:validate(k)
    assert len(bills)%2==0 and len({x['response_hash'] for x in bills if x['phase']=='finish'})==len(bills)//2
    for n in range(0,len(bills),2):
        reserve,end=bills[n:n+2]
        assert reserve['phase']=='reserve' and end['phase']=='finish' and reserve['id']==end['id']
        assert end['case']==reserve['case'] and end['cost']<=reserve['reserved'] and end['status']=='completed'
        assert end['usage']['input_tokens_details'].get('cache_write_tokens',0)==0
        assert spend(bills[:n+1])<=CAP
    for prefix in ['run1','run2','repeat']:
        a,d=[record(prefix+'_'+s) for s in 'ad']
        assert a['releases']==d['releases'] and a['thread']!=d['thread'] and a['turn']!=d['turn']
        assert a['program']==d['program'] and a['isolation']['binary']==d['isolation']['binary']
    main=report(['run1','run2'])
    repeat=report(['repeat'])
    assert sum(v['calls'] for pair in [main,repeat] for v in pair.values())==len(bills)//2
    assert round(sum(v['cost'] for pair in [main,repeat] for v in pair.values())*1e9)==spend(bills)
    results={'main':main,'replication':repeat,'api_cost_usd':spend(bills)/1e9,'model_calls':len(bills)//2}
    if '--save' in sys.argv:
        with (ROOT/'summary.json').open('x') as f:json.dump(results,f,indent=1)
    assert json.loads((ROOT/'summary.json').read_bytes())==results
    if (ROOT/'SHA256SUMS').exists():manifest(ROOT/'SHA256SUMS')
    print('All passed',results['api_cost_usd'])
if __name__=='__main__':verify()
