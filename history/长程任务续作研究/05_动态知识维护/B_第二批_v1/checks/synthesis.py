"""Offline checks of counts used in the batch conclusion, independent of the trial."""
from pathlib import Path
import csv,sys
from collections import Counter
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from collect import load,need,save
folder=root/'results/P3-2'
here=root/'checks'
def table(name):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig',newline='') as src:
        return list(csv.DictReader(src))
def total(xs,k):
    return sum(int(x[k]) for x in xs)
def main():
    need((root/'qc/P3-2.accepted.json').is_file(),'last receipt')
    items=load(here/'reference_age.json')['items']
    refs={}
    for x in items:
        for r in x['references']:
            k=x['project'],r['ref']
            need(refs.setdefault(k,r)==r,k)
    ref_counts=dict(items=len(items),target_only=total(items,'all_target'),since_only=total(items,'all_since'),
        multi_path=sum(x['paths']>1 for x in items),unique=len(refs),matching=sum(bool(r['exact_prior'])for r in refs.values()),
        whole_file=sum(any(v['whole_file'] for v in r['exact_prior'].values())for r in refs.values()))
    old={}
    for p in ('P1','P2','P3'):
        ids=load(root/'blind/private'/(p+'-1.json'))
        raw=load(here/'old_advice'/(p+'.json'))
        for method,anon in ids.items():
            for key,q in raw[anon].items():
                old[p,method,key]=q['分类']
    changes=table('changes')
    need(set(old)=={(x['project'],x['method'],x['key'])for x in changes} and len(changes)==len(old),'pairing')
    for x in changes:
        x['old']=old[x['project'],x['method'],x['key']]
    pairing=dict(classes=dict(Counter(old.values())),reassessed=dict(Counter(x['change']for x in changes)),
        marker_both_final=sum(x['co_final']=='True'for x in changes),first_only=sum(x['first_seen']!='—'and x['second_seen']=='—'for x in changes),
        current_with_independent_prior=sum(x['change']=='current' and x['old']=='原路径独立'for x in changes))
    marks=[row for p in ('P1','P2','P3') for row in load(here/'markers'/(p+'-2.json'))['rows']]
    need(sum(x['co_final'] for x in marks)==pairing['marker_both_final'] and
         sum(bool(x['first']['requests']) and not x['second']['requests'] for x in marks)==pairing['first_only'],'markers')
    ho,ju=table('handoffs'),table('judgments')
    mt=load(folder/'summary.json')['total']
    for key in ('delivered','passed','content','calls','critical','total','input','output','cached','retries'):
        need(total(ho,key)==mt[key],key)
    need(len(ju)==mt['all']['n']==total(ho,'n') and total(ju,'grounded')==mt['all']['grounded'],'row counts')
    exposure,costs=table('exposure'),table('costs')
    follow=[x for x in exposure if x['batch'].endswith('-2')]
    cur,=[x for x in costs if (x['project'],x['method'],x['stage'])==('all','all','2')]
    search=load(folder/'search.json')['totals']
    use=dict(prompt_chars=total(exposure,'prompt_chars'),folded_logical_requests=total(exposure,'folded_requests'),
        prior=total(follow,'prior_seen_distinct_chars'),dedup=total(follow,'distinct_chars'),
        r_prior=sum(int(x['prior_seen_distinct_chars'])for x in follow if x['method']=='R'),
        r_both=search['auto_both'],auto_all=search['auto_all'],manual_n=search['manual_n'],
        manual_topic=search['manual_topic'],manual_shown=search['manual_shown'])
    need(use['prior']==int(cur['also_in_prior'])and use['dedup']==int(cur['samepath_dedup'])and
        use['auto_all']==total(exposure,'auto_source_chars')and use['r_both']<=use['r_prior']<=use['prior'],'counts')
    by_stage={}
    for s in ['1','2']:
        x=[r for r in ho if r['stage']==s]
        by_stage[s]={k:total(x,k)for k in ('delivered','passed','n','grounded','calls','total')}
    data=dict(note='事后描述。参考行段以项目与完整版本定位去重。原件重叠按项目与方法配对，按相同路径、整文件和实际可见位置匹配。两种口径不可互换。代表行、旧处置判断均不计分。',references=ref_counts,
        transitions=pairing,costs=use,stages=by_stage)
    save(here/'synthesis.json',data)
    for k,d in data.items():
        if k!='note':print(k,d)
if __name__=='__main__':main()
