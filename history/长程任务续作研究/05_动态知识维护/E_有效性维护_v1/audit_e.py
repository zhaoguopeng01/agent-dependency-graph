"""Replay all requests/receipts without network and prepare masked assessment."""
import csv,io
from desk_pages import *
def readcsv(f):return list(csv.DictReader((P/f).open(encoding='utf-8-sig')))
def csvsave(f,rows):
 a=io.StringIO(newline='');w=csv.DictWriter(a,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows);seal(f,a.getvalue().encode('utf-8-sig'))
def standards(p,n):
 def table(f):return {x['event']:{k:y for k,y in x.items()if k!='period'}for x in readcsv(f)if int(x['period'])==n}
 a=table('audit/ref_'+p+'/gold.csv');b=table('audit/second/'+p+'.csv');assert a==b
 return a
def code(r):return h(fmt([r['period'],r['project'],r['trace']]).encode())[:10]
def folder(n,p,m):return P/'results'/str(n)/p/m
def allrows(n):
 for p in ('gw','ic'):
  for m in M:yield get(folder(n,p,m)/'result.json')
def sources(n,p,m):
 f=folder(n,p,m);st=get(f/'start.json');steps=get(f/'steps.json');docs=st['evidence']+[doc for s in steps for doc in s['received']]
 full={q['id']for q in docs if 'body'in q}
 ids={q['id']for q in docs if 'id'in q}
 text=collections.defaultdict(list)
 for doc in docs:
  if 'id'in doc:text[doc['id']].append(fmt(doc))
 return ids,full,set(k for li in st['inbox'].values()for k,ts,title in li),{k:' '.join(a)for k,a in text.items()}
refs={'gw':('authority','map','kindref','external'),'ic':('authority','position','search','external')}
values={'gw':['action','area','kind'],'ic':['action','stream','ra','dec','p']}
def norm(k,s):
 u=s.strip().casefold().replace('−','-')
 if k in ('area','p','ra','dec'):
  try:return float(u.replace(',',''))
  except:pass
 if k in ('authority','map','kindref','external','position','search'):u=re.sub('^gcn[ #]*','',u)
 return u
def auto(n,p,m,z,r):
 gold=standards(p,n);a=r['answer'] or {'rows':[]};rows=a['rows'];present=collections.Counter(x['event']for x in rows)
 ids,full,catalog,text=sources(n,p,m)
 assert set(gold)==set(z.targets(p,n));assert (ids|catalog)<=z.entries.keys()
 assert all(z.entries[k]['utc']<DATES[n]for k in ids|catalog)
 assert all(row['period']<n for row in get(folder(n,p,m)/'start.json')['prior'].values())
 keys=sorted(set(present)|set(gold));lines=[]
 for k in keys:
  row=next((q for q in rows if q['event']==k),{})
  x=gold.get(k,{})
  problems=[];flags=[];issues=[]
  if k not in gold:problems.append('extra')
  if present[k]!=1:problems.append('missing'if not present[k]else 'duplicate')
  if row and x:
   for field in x:
    u=norm(field,row[field]);target=norm(field,x[field])
    if u!=target:
     if field in refs[p]:flags.append(field+'='+str(u)+'/'+str(target))
     else:problems.append(field+'='+str(u)+'/'+str(target))
    if field in refs[p] and u!='-' and u not in (catalog if field=='external'else ids):issues.append('unseen:'+str(u))
   for f,ref in [('area','map'),('kind','kindref'),('ra','position'),('dec','position'),('p','search')]:
    if f in row and row[f]!='-' and norm(ref,row[ref])in ids:
     raw=text[norm(ref,row[ref])].casefold()
     if row[f].strip().casefold().lstrip('+')not in raw:issues.append('check:'+f)
  early=[x[f]for f in refs[p]if x and x[f]!='-' and z.entries[x[f]]['utc']<DATES[n-1]]
  lines.append(dict(n=n,p=p,arm=m,code=code(r),event=k,early=' '.join(sorted(set(early))),problems=' '.join(problems),flags=' '.join(flags),issues=' '.join(issues),decision=int(bool(x) and present[k]==1 and row.get('action','').upper()==x.get('action')),fields=int(not problems),exact=int(not any((problems,flags,issues)))))
 return lines
def process(n,check=True):
 z=Register()
 for i,seq in series():
  z.refresh(seq)
  if i==n:break
 cards={};flags=[];costs=[];sessions={};bills={}
 for r in allrows(n):
  p=r['project'];m=r['arm'];c=code(r)
  if check:assert task(z,p,n,m,False)==r
  rows=auto(n,p,m,z,r);flags.extend(rows)
  f=folder(n,p,m)
  a=dict(code=c,project=p,period=n,answer=r['answer'],failed=r['failed'])
  assert cards.setdefault(c,a)==a
  counts=collections.Counter()
  for u,k in zip(r['bills'],r['trace']):
   assert k==u['request_sha256'] and sessions.setdefault(u['thread'],k)==k
   assert bills.setdefault(k,u)==u
   assert u['stop']=='stop'and u['window']==475000
   for field in ['input','output','retries','wall','cached']:counts[field]+=u[field]
   assert g.sha(g.fmt(get('calls/'+k+'/request.json')))==k
  assert r['tokens']==counts['input']+counts['output']
  assert r['failed']or (r['tokens']<=128000 and r['answer']is not None)
  costs.append(dict(n=n,p=p,arm=m,code=c,eligible=len(standards(p,n)),rows=len(rows),ok=sum(x['exact']for x in rows),failed=r['failed'],tokens=r['tokens'],calls=len(r['trace']),material=r['material'],**counts))
 assert len(costs)==10
 dest=P/f'check/{n}'
 csvsave(dest/'rows.csv',flags);csvsave(dest/'cost.csv',costs)
 dump(dest/'orders.json',[cards[c]for c in sorted(cards)])
 dump(dest/'usage.json',dict(model=t.ident(),period=n,utc_end=DATES[n],archive=len(z.entries),unique_calls=len(bills),unique_orders=len(cards),tokens=sum(u['input']+u['output']for u in bills.values()),retries=sum(u['retries']for u in bills.values())))
 print('REVIEW',get(dest/'usage.json'))
 print('flags',[(x['code'],x['event'],x['problems'],x['flags'],x['issues'])for x in flags if not x['exact']])
if __name__=='__main__':process(int(sys.argv[1]))
