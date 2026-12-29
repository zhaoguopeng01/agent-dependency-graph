"""Additional paired ablation with held-fixed pre-decision registers. Original calls stay read-only."""
from audit_e import *
D=P/'extra'
class Alt(Register):
 def selected(self,p,n,m):
  assert m=='U'
  seq=super().selected(p,n,'F')
  latest={x['event']:x['id']for x in seq if list(x['extract'])==['external']}
  return [x for x in seq if list(x['extract'])!=['external'] or latest[x['event']]==x['id']]
def prev(p,n,m):
 a=get(folder(n,p,'F')/'start.json')['prior'];b=get(folder(n,p,'G')/'start.json')['prior']
 assert a==b
 return a
def secondary(where,prompt,form,live):
 fp=g.sha(g.fmt(g.bridge.request('G',prompt,form)))
 home=P/'calls'/fp
 old=home.exists()
 calls=[];ans=v.call(home if old else D/'calls'/fp,prompt,form,live and not old,calls)
 assert calls[0]['request_sha256']==fp and calls[0]['input']>=t.count(prompt)*.91
 return json.loads(ans),calls[0],fp
def make():
 z=Alt()
 for i,s in series():
  z.refresh(s)
  for p in ['gw','ic']:
   v0,_=init(z,p,i,'U',prev(p,i,'U'))
   cost=next(int(x['external_once'])for x in readcsv('summary/sensitivity.csv')if x['n']==str(i)and x['p']==p)
   assert t.count(fmt(v0))==cost
   yield z,i,p
def run_alt(mode):
 cfg={f:h((P/f).read_bytes()) for f in ['locks/initial.json','locks/pass6.json','desk_e.py','desk_pages.py','unique_e.py','memory_e.py','audit_e.py','docs/05_去重诊断.md','summary/sensitivity.csv','summary/refsheets.csv']}
 if mode=='lock':
  list(make());dump('locks/extra_final.json',dict(at=g.utc(),files=cfg));return
 assert get('locks/extra_final.json')['files']==cfg
 if mode=='later':g.install()
 if mode=='later':assert (D/'first.json').is_file()
 desk_e.P=D;desk_e.newstate=prev;desk_e.query=secondary
 def do(q):
  z,n,p=q
  return task(z,p,n,'U',mode!='offline')
 if mode=='later':
  # Keep one independent prefix per date, including only information visible at that date.
  import copy
  jobs=[(copy.deepcopy(z),n,p)for z,n,p in make()if (n==1)==(mode=='first')]
  with cf.ThreadPoolExecutor(max_workers=3)as pool:list(pool.map(do,jobs))
 cards={};out=[];checks=[];refs={};reuse=set();all_used=set()
 for z,n,p in make():
  if mode=='first'and n>1:break
  r=task(z,p,n,'U',False)
  assert not r['failed']and len(r['answer']['rows'])==len(standards(p,n))
  assert r['tokens']<=128000
  for k,u in zip(r['trace'],r['bills']):
   assert u['request_sha256']==k and u['stop']=='stop' and u['window']==475000 and u['thread'] not in all_used
   all_used.add(u['thread'])
   if (P/'calls'/k).exists():reuse.add(k)
   else:refs[k]=u
  c=code(r);old={code(old)for old in allrows(n)}
  if c not in old:cards[c]=dict(period=n,project=p,answer=r['answer'],failed=r['failed'],code=c)
  import audit_e
  audit_e.folder=lambda n,p,m: D/'results'/str(n)/p/m
  try:rows=auto(n,p,'U',z,r)
  finally:audit_e.folder=folder
  checks.extend(rows)
  out.append(dict(n=n,p=p,code=c,rows=len(rows),ok=sum(x['exact']for x in rows),calls=len(r['trace']),tokens=r['tokens'],wall=sum(x['wall']for x in r['bills']),old=c in old))
 info=dict(new=len(refs),reused=len(reuse),spent=sum(x['input']+x['output']for x in refs.values()),retries=sum(x['retries']for x in refs.values()),total=sum(x['tokens']for x in out),ok=sum(x['ok']for x in out))
 print(info,[x for x in checks if not x['exact']])
 if mode=='first':dump('extra/first.json',info);return
 dump('extra/summary.json',info);csvsave('extra/cost.csv',out);csvsave('extra/checks.csv',checks)
 dump('extra/orders.json',[cards[k]for k in sorted(cards)])
if __name__=='__main__':
 mode=sys.argv[1];assert mode in ('lock','first','later','offline');run_alt(mode)
