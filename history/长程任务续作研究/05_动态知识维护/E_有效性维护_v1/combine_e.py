"""Consolidate deduplicated receipts, matched comparisons and review outcomes."""
from gate_e import *
def judgements(n):
 x,y=reviews(n,'one'),reviews(n,'two')
 rules=get('audit/rulings.json')
 chosen={}
 for k,a in x.items():
  b=y[k]
  if k in rules:
   vote=rules[k]
  elif a['grade']==b['grade']=='ok':vote={'harm':[],'note':''}
  else:raise Exception(('needs ruling',k,a,b))
  chosen[k]=dict(n=n,code=k,one=a['grade'],two=b['grade'],agree=int(a['grade']==b['grade']),note1=a['note'],note2=b['note'],harm=' '.join(vote['harm']),note=vote['note'])
 return chosen
def collect(last=6):
 matrix=[];checks=[];bill=[];units=[];refsheets=[];sessions={};receipts={};merged=[];ordmap={};marks=[];ns=0;details=[]
 for n in range(1,last+1):
  a=judgements(n);marks.extend(a.values())
  rows=readcsv(f'check/{n}/rows.csv')
  cs=readcsv(f'check/{n}/cost.csv')
  for entry in cs:
   p,m,c=entry['p'],entry['arm'],entry['code'];d=folder(n,p,m)
   r=get(d/'result.json');ns+=1
   for fp,b in zip(r['trace'],r['bills']):
    assert sessions.setdefault(b['thread'],fp)==fp
    assert receipts.setdefault(fp,b)==b
   assert code(r)==c
   assert len(r['bills'])==int(entry['calls'])
   grade=a[c];gold=standards(p,n)
   group=[q for q in rows if q['arm']==m and q['p']==p]
   assert len(group)==int(entry['rows'])
   wrong_text=set(grade['harm'].split())
   assert wrong_text<=set(q['event']for q in group)
   snap=get(d/'start.json');evd={a['id']for a in snap['evidence']};prior=snap['prior']
   inp=folder(n,p,m)
   for q in group:
    k=q['event'];q['prior']=int(k in prior)
    listed=gold.get(k,{})
    core={listed[ref] for ref in refs[p] if listed and ref!='external'and listed[ref]!='-'}
    q['initial_cover']=int(core<=evd);q['missing_initial']=' '.join(sorted(core-evd))
    q['manual']=int(k in wrong_text);q['valid']=int(q['exact']=='1' and k not in wrong_text and not r['failed'])
    q['has_earlier']=int(bool(q['early']))
    details.append(q)
    units.append(dict(n=n,p=p,event=k,method=m,code=c,verdict=q['valid'],answer=fmt([y for y in (r['answer']or{}).get('rows',[])if y['event']==k]),expected=fmt(listed),raw=str((d/'result.json').relative_to(P))))
   num=sum(q['valid']for q in group)
   direct=int(num==len(gold)==len(group)and not r['failed'])
   adjudicated=int(all(q['exact']=='1' for q in group) and len(group)==len(gold)and not r['failed'])
   assert not direct or adjudicated
   bill.append(dict(**entry,ready=direct,table=adjudicated,valid=num,source_prefill=t.count(fmt(snap)),historical=sum(q['has_earlier']for q in group),had_prior=len(prior)))
   ordmap[n,p,m]=c
 assert len(receipts)==len(sessions)
 for target in ['all','gw','ic','nonempty']:
  for m in M:
   b=[x for x in bill if x['arm']==m and (target=='all'or target==x['p'] or target=='nonempty'and int(x['eligible']))]
   v=[x for x in details if x['arm']==m and target in ('all','nonempty',x['p'])]
   if not b:continue
   group=lambda a:[e for e in v if e[a]]
   def sumall(b,k):return sum(int(y[k])for y in b)
   checks.append(dict(project=target,method=m,duties=len(b),completed=sumall(b,'ready'),table=sumall(b,'table'),rows=sumall(b,'eligible'),valid=sumall(v,'valid'),strict_table=sumall(v,'exact'),fields=sumall(v,'fields'),action=sumall(v,'decision'),initial_support=sumall(v,'initial_cover'),unique=len(set(x['event']for x in v)),always_ok=len(set(x['event']for x in v)-set(x['event']for x in v if not x['valid'])),earlier=len(group('has_earlier')),early_ok=sumall(group('has_earlier'),'valid'),recurring=len(group('prior')),recurring_ok=sumall(group('prior'),'valid'),tokens=sumall(b,'tokens'),input=sumall(b,'input'),output=sumall(b,'output'),cached=sumall(b,'cached'),preamble=sumall(b,'source_prefill'),material=sumall(b,'material'),model_calls=sumall(b,'calls'),seconds=round(sum(float(y['wall'])for y in b),3)))
 def pair(data,keys,method,criterion):
  z={}
  for row in data:z.setdefault(tuple(row[k]for k in keys),{})[row['arm']]=int(row[criterion])
  for other in M.replace('G',''):
   gains=[k for k,y in z.items()if y['G']>y[other]]
   losses=[k for k,y in z.items()if y['G']<y[other]]
   matched=len(set(z.keys()))
   matrix.append(dict(unit=method,comparison='G-'+other,n=matched,gain=len(gains),loss=len(losses),net=len(gains)-len(losses),tie=matched-len(gains)-len(losses),gain_keys=fmt(gains),loss_keys=fmt(losses)))
 pair(details,['p','n','event'],'event','valid')
 pair(details,['p','n','event'],'content','fields')
 pair([y for y in details if y['has_earlier']],['p','n','event'],'earlier','valid')
 pair(bill,['p','n'],'duty','ready')
 for k,b in receipts.items():refsheets.append(dict(sha=k,**b))
 return locals()
def finish():
 out=collect();items=out['details'];b=out['bill'];checks=out['checks']
 assert len(items)==285 and len(b)==60
 for key in ('marks','bill','details','units','matrix','refsheets','checks'):csvsave(f'summary/{key}.csv',out[key])
 assert set(out['receipts'])=={d.name for d in (P/'calls').iterdir()if d.is_dir()}
 assert all(set(m['code']for m in out['marks'])>=set(get('audit/rulings.json')) for _ in [0])
 r=out['refsheets']
 info=dict(orders=len(out['marks']),positions=len(b),calls=len(r),input=sum(y['input']for y in r),output=sum(y['output']for y in r),billed=sum(y['input']+y['output']for y in r),retries=sum(y['retries']for y in r),same_grade=sum(y['agree']for y in out['marks']),extra_field_errors=sum(y['manual']for y in items))
 dump('summary/volume.json',info)
 print(info)
 for x in checks[:5]:print(x)
 for x in out['matrix']:
  if x['gain']+x['loss']:print(x)
if __name__=='__main__':finish()
