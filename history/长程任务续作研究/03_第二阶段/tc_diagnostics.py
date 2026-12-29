"""Post-hoc, descriptive only. Distinguish total file count, actual exposures, mistakes and work."""
import statistics as st, collections, csv, json, itertools,math
from pathlib import Path
from prepare import D,read,write
from workspace import source
from grade import ARMS
from recheck import savecsv
def paired_median(a,b,measure,idx,ids):
 return st.median(idx[k,a][measure]-idx[k,b][measure] for k in ids)
def power(n,p):
 # If there is zero chance of harm, six gains are needed for exact 2-sided McNemar at .05.
 return sum(math.comb(n,m)*p**m*(1-p)**(n-m) for m in range(6,n+1))
def run():
 dst=D/'analysis'
 cat=read(D/'meta/catalog.json');tasks=read(D/'meta/tasks.json');gold=read(D/'judge/tc.json')
 scores=read(dst/'tc_items.json')
 base={(r['id'],r['arm']):r for r in scores}
 ids=list(dict.fromkeys(x['id']for x in scores))
 items=[]
 for s in scores:
    key=s['id'];arm=s['arm'];n={'v1':1,'v2':2}.get(arm,3)
    expected=gold[key][:n];title=tasks[key]['title']
    info=read(D/'out'/key/arm/'final.json')
    a,b,c=tasks[key]['checkpoints']
    seen=set(tuple(pair)for z in info['trace'] for pair in z['seen'])
    documents={k for k,j in seen}
    body={(k,j)for k,j in seen if not source(cat[k]['path'])[j-1].lstrip().startswith('#')}
    body_docs={k for k,j in body}
    old={(k,j)for k,j in seen if cat[k]['month']<a}
    post={k for k,j in seen if cat[k]['month']>b}
    original={k for k,j in seen if a<=cat[k]['month']<=b}
    ops=[op for z in info['trace']for op in z['ops']]
    scopes=[op.split()[1] if len(op.split())>=2 else '*' for op in ops if op.strip() and op.split()[0].lower()in ('outline','decisions','grep','read','open')]
    def matches(i):return bool(s['data'][i]['value'] and s['data'][i]['queue'] and s['data'][i]['doc'])
    if s['ok']:diagnosis='通过'
    elif not s['latest']:
        if s['miss']:diagnosis='最新决定错误且未见该节正文'
        elif s['seen_wrong']:diagnosis='关键行已给出仍误判'
        else:diagnosis='该节有曝光但未见关键行而误判'
    elif s['old_mistakes']:diagnosis='最新决定对，旧记录有误'
    elif not s['latest_doc']:diagnosis='最新决定对但引错日档'
    else:diagnosis='工单或处置格式等其他错误'
    older_wrong=int(any(not matches(i) for i in range(n-1)))
    inherited=int(any(not matches(i) and not all(base[key,'v'+str(n-1)]['data'][i][v] for v in ('value','queue','doc')) for i in range(n-1)))
    corrections=int(any(matches(i) and not all(base[key,'v'+str(n-1)]['data'][i][v] for v in ('value','queue','doc')) for i in range(n-1)))
    read_all=sum(all((d,j+1)in seen for j,l in enumerate(source(cat[d]['path']))if l.strip())for d in documents)
    total_chars=sum(len(source(cat[d]['path'])[j-1])for d,j in seen)
    legacy_chars=sum(len(source(cat[d]['path'])[j-1])for d,j in old)
    items.append(dict(id=key,arm=arm,ok=s['ok'],latest=s['latest'],problem=diagnosis,files=info['start']['documents'],
         shown_docs=len(documents),body_docs=len(body_docs),all_lines_docs=read_all,pre_A=len({d for d,j in old}),
         pre_A_body=len({d for d,j in (body&old)}),between_A_B=len(original),after_B=len(post),
         shown_source_chars=total_chars,pre_A_chars=legacy_chars,internal_files=info['start']['internal_files'],
         used_new=int(any(z.upper()=='NEW' for z in scopes)),used_all=int('*'in scopes),n_ops=len(ops),
         read_v1=int(any('v1-'in op for op in ops)),old_wrong=older_wrong,previous_wrong_retained=inherited,prior_fixed=corrections,
         history_anchors=sum(x['anchor']for x in s['data'][:-1]),last_anchor=int(s['data'][-1]['anchor']),
         prompt_tokens=s['inp'],completion_tokens=s['out'],tokens=s['inp']+s['out'],seconds=s['seconds'],calls=s['turns']))
 assert all(x['pre_A']==0 for x in items if x['arm']in ('v1','v2','short'))
 savecsv(dst/'exposure.csv',items)
 idx={(x['id'],x['arm']):x for x in items}
 res=dict(n=len(ids),arms={})
 for arm in ARMS:
    group=[idx[t,arm]for t in ids]
    def v(key):return [i[key]for i in group]
    sums={k:sum(v(k))for k in ['used_new','used_all','read_v1','old_wrong','previous_wrong_retained','prior_fixed','history_anchors','last_anchor','all_lines_docs','tokens','seconds','calls','pre_A_chars','shown_source_chars']}
    sums['seconds']=round(sums['seconds'],2)
    med={k:st.median(v(k))for k in ['files','shown_docs','body_docs','pre_A','pre_A_body','between_A_B','after_B','tokens','seconds','calls','n_ops','shown_source_chars']}
    res['arms'][arm]=dict(total=sums,median=med,without_extra=sum(i==0 for i in v('pre_A')),without_extra_body=sum(i==0 for i in v('pre_A_body')),
                       more_than_five=sum(i>5 for i in v('shown_docs')),more_than_five_body=sum(i>5 for i in v('body_docs')),
                       min_files=min(v('files')),max_files=max(v('files')),max_touched=max(v('shown_docs')),types=dict(collections.Counter(v('problem'))))
 for a,b in [('full','short'),('repeat','full'),('evidence','full')]:
    differences={k:paired_median(a,b,k,idx,ids)for k in ['files','shown_docs','tokens','seconds','calls']}
    res[a+'_'+b]=dict(median_change=differences,
        pct_token_change=round(100*(res['arms'][a]['total']['tokens']/res['arms'][b]['total']['tokens']-1),2),
        fewer_tokens=sum(idx[t,a]['tokens']<idx[t,b]['tokens'] for t in ids),
        equal_delivery=sum(idx[t,a]['ok']==idx[t,b]['ok']for t in ids),
        equal_latest_outcome=sum(base[t,a]['observed_value']==base[t,b]['observed_value']for t in ids))
 res['all_3_on_full']=[t for t in ids if all(idx[t,a]['ok'] for a in ['v1','v2','full'])]
 res['ceiling_gains_possible']=sum(1-idx[t,'full']['ok']for t in ids)
 res['remaining']=24-len(ids)
 res['max_possible_gains_at_24']=res['ceiling_gains_possible']+res['remaining']
 res['power_zero_harm_24']={str(q):round(power(24,q),6) for q in (.05,.10,.15,.20,.25,.30)}
 res['independent_zero_event_upper_95']=1-0.05**(1/len(ids))
 res['size_for_80pct_power_no_harm']={str(q):next(n for n in range(6,1000)if power(n,q)>=.8) for q in (.05,.10,.15,.20)}
 write(dst/'tc_diagnostics.json',res)
 print('complete',len(ids),'ceiling for gains at n=24',res['max_possible_gains_at_24'],'3x pass',len(res['all_3_on_full']))
 for a in ARMS[2:]:
    z=res['arms'][a]
    print(a,'no old exposure',z['without_extra'],'>5',z['more_than_five'],'median files, body, tokens',*(z['median'][k]for k in ('files','body_docs','tokens')),z['types'])
if __name__=='__main__':run()
