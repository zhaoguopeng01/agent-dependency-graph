"""Read-only decision review. It cannot start experiments or authorize a release."""
import sys,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
def check(ok,note):
    if not ok:raise ValueError(note)
def file(name):
    return json.loads((root/name).read_bytes())
def manifest(base,entry):
    lines=(base/entry).read_text().splitlines()
    for line in lines:
        digest,path=line.split('  ',1)
        check(hashlib.sha256((base/path).read_bytes()).hexdigest()==digest,'input drift: '+path)
    return len(lines)
def stats(actual,labels):
    n=dict(hit=0,extra=0,miss=0,uncertain=0)
    check(actual.keys()==labels.keys(),'case drift')
    for k,t in labels.items():
        marked=set(actual[k])
        need,safe,u=[set(t[field]) for field in ('need','safe','uncertain')]
        check(not (need&safe or need&u or safe&u) and marked<=need|safe|u,'partition')
        for field,values in [('hit',need&marked),('extra',safe&marked),('miss',need-marked),('uncertain',u&marked)]:n[field]+=len(values)
    return n
def main():
    old=[manifest(root.parent/'G5_3_v1','SHA256SUMS'),manifest(root.parents[1]/'论文实验线/离线接入_v4','SHA256SUMS')]
    for group in ['evidence/program','evidence/prereg','evidence/first','second/second','second/output',
                  'transfer/lock','transfer/stream','transfer/pred']:manifest(root,group+'.sha256')
    manifest(root/'ops','SHA256SUMS')
    labels=['independent','independent_b','independent_c']
    results=['evidence/first.json','second/pred_b.json','transfer/pred.json']
    logged=['evidence/judge.json','second/score_b.json','transfer/scores.json']
    tests={}
    for i,batch in enumerate('ABC'):
        gold=file(labels[i]+'/gold.json')
        observed=file(results[i]);summary=file(logged[i])
        if i==2:
            observed={k:v['observations'] for k,v in observed['rows'].items()}
            summary=summary['metrics']
        metrics={}
        for name in (['native','first','union'] if i<2 else list(summary)):
            cm=stats({k:r[name] for k,r in observed.items()},gold)
            saved=summary[name]
            for field,v in cm.items():
                expected=saved[({'extra':'other','uncertain':'unknown'} if i<2 else {}).get(field,field)]
                check(v==expected,'score drift')
            metrics[name]=cm
        test=metrics['union' if i<2 else 'r2_semantic']
        ref=metrics['native']
        tests[batch]=dict(counts=metrics,pass_selectivity=test['miss']==0 and test['extra']<ref['extra'])
    trial=file('ops/evidence.json')['trials']
    check(trial['stale']['different'] and not trial['scan']['different'] and not trial['index']['different'],'control issue')
    total=sum(len(x['changed']) for x in trial['full']['stages'][1:])
    result=dict(frozen_files=old,blind=tests,calculation_changes=total,
        guarded_status='research_only',formal_model_requests=0,
        same_trace_comparison='no independent gain on computed outputs',
        open_requirements=['native task use without special hints','lower net review burden at full recall',
            'decision correctness against information-matched control','accounting from ingestion through handoff'])
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
