"""Exploratory within-profile comparisons. No pooling or substitution for the 24-item TC39 test."""
from revision_run import verify,ARMS,loc,read,D,write
from revision_tasks import SPECS
from pathlib import Path
import csv,json,statistics
def score(r,a):
 folder=loc(r,a)
 meta=read(D/'cw_local'/'requests'/r/(a+'.json'))
 *_,numbers,action,focus=SPECS[r]
 result=read(folder/'result.json');answer=json.loads(result['choices'][0]['message']['content'])
 assert answer.pop('brief')==(folder/'brief.md').read_text()
 assert answer==read(folder/'handover.json')
 route=answer['route']==action
 text=bool((folder/'brief.md').read_text().strip() and answer['action'].strip())
 count=len(numbers)
 pred=answer['numbers'];f=[int(j<len(pred) and abs(v-pred[j])<1e-6) for j,v in enumerate(numbers)]
 exact=bool(all(f) and len(pred)==count)
 cite=answer['source_ids']
 newest={}
 for lbl in meta['labels']:newest[lbl[0]]=max(lbl,newest.get(lbl[0],''))
 citations=set(focus)<=set(cite)<=set(newest.values()) and len(set(cite))==len(cite)
 return dict(id=r,arm=a,ok=int(exact and route and text and citations),numbers=int(exact),route=int(route),cites=int(citations),
   core=int(exact and route and text),n_correct=sum(f),n_targets=count,nonempty=int(text),versions=len(meta['labels']),
   docs=len(newest),add_chars=meta['extra_chars'],chars=len(meta['text']),inputs=result['usage']['prompt_tokens'],
   outputs=result['usage']['completion_tokens'],seconds=round(result['audit']['elapsed_seconds'],3),
   predicted=pred,expected=numbers,observed_route=answer['route'],expected_route=action,sources=cite)
def report():
 lk,cursor=verify()
 rows=[score(*x)for x in lk['schedule'][:cursor]]
 if not rows:return
 ids=[x[0]for x in lk['schedule'][:cursor//len(ARMS)*len(ARMS):len(ARMS)]]
 data={(x['id'],x['arm']):x for x in rows}
 byarm={}
 for a in ARMS:
    part=[data[r,a]for r in ids]
    def total(f):return sum(x[f]for x in part)
    byarm[a]={k:total(k) for k in ('ok','numbers','route','cites','core','n_correct','n_targets','inputs','outputs','nonempty')}
    byarm[a]['median_versions']=statistics.median([x['versions'] for x in part]) if part else None
 pairs={}
 for a,b in [('archive','live'),('recent','live'),('highlight','archive'),('highlight','background'),('reversed','archive')]:
    wins=[r for r in ids if data[r,a]['ok']>data[r,b]['ok']]
    harm=[r for r in ids if data[r,a]['ok']<data[r,b]['ok']]
    pairs[a+'_vs_'+b]=dict(wins=wins,harm=harm,tie=len(ids)-len(wins)-len(harm))
 result={'n':len(ids),'included':ids,'calls':cursor,'on_both_archive_orders_failed':[k for k in ids if not data[k,'archive']['ok'] and not data[k,'reversed']['ok']],'arms':byarm,'pairs':pairs}
 out=D/'analysis'
 write(out/'revision_summary.json',result)
 write(out/'revision_items.json',rows)
 with (out/'revision_items.csv').open('w',encoding='utf-8-sig',newline='')as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print('paired profiles',len(ids),'calls',cursor,'ok',{k:v['ok'] for k,v in byarm.items()},'failures',[(x['id'],x['arm'])for x in rows if not x['ok']])
if __name__=='__main__':report()

