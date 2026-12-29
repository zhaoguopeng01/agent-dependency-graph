"""No calls. Hold inbox and prior fixed to F. Vary compression in initial evidence only."""
from audit_e import *
def compute():
 s=[];costs=readcsv('summary/bill.csv')
 for n in range(1,7):
  for p in ('gw','ic'):
   a=get(folder(n,p,'F')/'start.json');b=get(folder(n,p,'G')/'start.json')
   assert not a['more'] and not b['more'] and a['inbox']==b['inbox']
   def score(material):return t.count(fmt(dict(a,evidence=material)))
   def omit(u,tag):
    return [x for x in u if x['event']!=tag]
   def isext(x):return list(x['extract'])==['external']
   ef=a['evidence'];eg=b['evidence']
   # Leave all scientific paragraphs intact. Remove duplicate external titles already in shared inbox.
   keep={}
   for x in ef:
    if isext(x):keep[x['event']]=x['id']
   lite=[x for x in ef if not isext(x)or keep[x['event']]==x['id']]
   x={y['arm']:int(y['tokens']) for y in costs if y['p']==p and int(y['n'])==n}
   delta=score(ef)-score(eg)
   tags=sorted(a['inbox'],key=lambda tag:-len(a['inbox'][tag]))
   largest=tags[0]if tags else ''
   k='S240422ed'
   s.append(dict(n=n,p=p,F=score(ef),external_once=score(lite),G=score(eg),diff=delta,by_external=score(ef)-score(lite),scientific=score(lite)-score(eg),S240422ed=int(k in tags),remaining_without_one=score(omit(ef,k))-score(omit(eg,k)),largest=largest,degree=len(a['inbox'].get(largest,[])),actual_token_diff=x['F']-x['G']))
 csvsave('summary/sensitivity.csv',s)
 def total(key):return sum(q[key]for q in s)
 print({k:total(k)for k in ['F','external_once','G','diff','by_external','scientific','remaining_without_one','actual_token_diff']})
 print('hours with S240422ed',sum(v['actual_token_diff']for v in s if v['S240422ed']))
if __name__=='__main__':compute()
