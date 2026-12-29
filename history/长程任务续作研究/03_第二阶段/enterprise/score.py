"""Locked supplementary criteria, paired by project. Never use the number of calls as n."""
from judge import *
from grade import paired
from recheck import savecsv
from allocate import save
from office import ids,file_key
import statistics as st
def formal(k,a):
 row=read(path(k,a)/'final.json')
 sel=read(D/'allocation.json')
 t=sel['tasks'][k]
 present=ids(t,a,sel['background'])
 def valid(s):
    return bool(re.fullmatch('F[0-9]{6}',s))and 1<=file_key(s)<=511962 and (present is None or file_key(s)in present)
 seen=set(row['attached'])
 for tr in row['trace']:seen.update(tr['seen'])
 prior=set()
 if row['uses_history']:
    prev=read(path(k,'initial')/'final.json')['answer']
    prior=set(prev['sources'])
 new=set(map(label,t['packet']));all_ref=new|{label(t['initial'])}
 ans=row['answer'];cite=set(ans['sources'])
 shape=bool(ans['memo'].strip()and ans['action'].strip()and cite and all(valid(s)for s in cite))
 visited=bool(cite)and cite<=(seen|prior)
 seen_new=seen&new
 return dict(id=k,arm=a,docs=row['records'],turns=row['turns'],input=row['input'],output=row['output'],cached=row['cached'],seconds=row['seconds'],
    shape=int(shape),cites_traceable=int(visited),exposed=len(seen),sources=len(cite),assigned_new=len(new),new_seen=len(seen_new),
    new_absent=sorted(new-seen),all_new=int(new<=seen),any_new=int(bool(seen_new)),new_cited=len(cite&new),official_cited=len(cite&all_ref),
    no_prior=int(not row['uses_history']))
def joint(row,reviews,ref):
 assert len(reviews)==2
 m=len(ref['rubric'])
 f=[set(x['failed'])for x in reviews]
 missing=sorted(f[0]|f[1]);common=sorted(f[0]&f[1])
 sound=[r['core']and r['usable']and not r['errors']for r in reviews]
 semantic=[int(valid and not z)for valid,z in zip(sound,f)]
 judged=[int(z and row['shape'])for z in semantic]
 ok=min(judged);relaxed=int(all(sound)and sum(map(len,f))<=.2*m+1e-8 and row['shape'])
 dual=dict(pass_a=judged[0],pass_b=judged[1],disagree=int(judged[0]!=judged[1]),ok=ok,
    ok_no_format=min(semantic),ok_trace=int(ok and row['cites_traceable']),ok_either=max(judged),practical=relaxed,
    correct=int(all(r['core']and not r['errors']for r in reviews)),
    both_core_fail=int(all(not r['core']or r['errors']for r in reviews)),
    fulfilled=1-sum(map(len,f))/(2*m),n_facts=m,missed_by_either=missing,missed_by_both=common,
    fact_agree=m-len(f[0]^f[1]))
 dual['screen']=int(dual['both_core_fail']and not row['all_new']and not ok)
 return dict(family=ref['family'],**row,**dual)
def tabulate(rows,family):
 items=[r for r in rows if r['family']==family]
 index={(r['id'],r['arm']):r for r in items}
 keys=sorted({r['id']for r in items})
 arms={};comparisons={}
 for a in ARMS:
    group=[index[k,a]for k in keys]
    def total(key):return sum(row[key]for row in group)
    arms[a]={k:total(k)for k in ('ok','ok_no_format','ok_either','ok_trace','practical','pass_a','pass_b','disagree','correct','both_core_fail','shape','screen','assigned_new','new_seen','all_new','any_new','turns','input','output','cached','n_facts','fact_agree')}
    arms[a].update(median_touched=st.median(x['exposed']for x in group),median_calls=st.median(x['turns']for x in group),
       mean_facts=st.mean(x['fulfilled']for x in group),time_seconds=round(total('seconds'),2))
 for x,y in [('evidence','full'),('repeat','full'),('full','small'),('full','fresh'),('evidence','repeat')]:
    comparisons[x+'_vs_'+y]={s:paired([index[k,x][s]for k in keys],[index[k,y][s]for k in keys])for s in ('ok','correct','ok_either','practical','ok_no_format','ok_trace')}
 stable=[k for k in keys if index[k,'full']['screen']and index[k,'repeat']['screen']and
    set(index[k,'full']['new_absent'])&set(index[k,'repeat']['new_absent'])]
 return dict(n=len(keys),arms=arms,paired=comparisons,stable_candidates=stable,
   strict_recovered=[k for k in stable if index[k,'evidence']['ok']],
   both_failed=[k for k in keys if not index[k,'full']['ok']and not index[k,'repeat']['ok']],
   gained=[k for k in keys if not index[k,'full']['ok']and index[k,'evidence']['ok']],
   lost=[k for k in keys if index[k,'full']['ok']and not index[k,'evidence']['ok']])
def report():
 lk=guard();verify_predictions(lk)
 assert judge_status(lk)==len(lk['judging'])
 reviews={};cost=collections.Counter()
 for j,(k,a,panel)in enumerate(lk['judging']):
    p=place(j);prompt,spec=packet(k,a,panel)
    response=record(p,prompt,spec,True)
    out=norm(k,response,panel)
    assert out==read(p/'review.json')
    reviews[k,a,panel]=out
    cost.update({'input':response['usage']['prompt_tokens'],'output':response['usage']['completion_tokens'],'seconds':response['audit']['elapsed_seconds']})
 key=read(D/'assessment/key.json')
 rows=[]
 for k,a in lk['schedule']:
    val=joint(formal(k,a),[reviews[k,a,i]for i in range(2)],key[k]);rows.append(val)
 data={g:tabulate(rows,g)for g in ['update','process']}
 # Adjust two supplementary descriptive paired tests; no merging with the TC39 validation.
 pv=sorted((data[g]['paired']['evidence_vs_full']['ok']['p'],g)for g in data)
 data[pv[0][1]]['holm']=min(1.,2*pv[0][0]);data[pv[1][1]]['holm']=min(1.,max(pv[1][0],2*pv[0][0]))
 data['grader_usage']=dict(cost);data['grader_usage']['n']=len(reviews)
 data['actor_usage']={field:sum(row[field]for row in rows)for field in ('input','output','turns','seconds','cached')}
 save(D/'analysis/items.json',rows);save(D/'analysis/results.json',data)
 savecsv(D/'analysis/items.csv',rows)
 for g in ('update','process'):
    print(g,{a:y['ok']for a,y in data[g]['arms'].items()},data[g]['paired']['evidence_vs_full']['ok'],'stable candidates',data[g]['stable_candidates'])
if __name__=='__main__':report()
