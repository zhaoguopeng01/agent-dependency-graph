"""Post hoc field-format sensitivity. Only the IDs actually returned by Sol are eligible."""
import sqlite3
from audit_e import *
def importable(ledger,n,p,k,ids,docs,rule):
 ref=ids.split(',')
 if rule=='date' and len(ref)>1 and all(i.strip() in docs for i in ref):
  ref=[max((i.strip()for i in ref),key=lambda i:docs[i])]
 if rule=='number' and len(ref)>1 and all(i.strip() in docs for i in ref):
  ref=[max((i.strip()for i in ref),key=int)]
 if len(ref)!=1 or ref[0]!='-'and ref[0] not in docs:return 'REJECT'
 raw=ref[0]
 ledger.execute('insert into imported values (?,?,?,?)',(n,p,k,None if raw=='-'else int(raw)))
 return raw
def run():
 output=[]
 for m in M:
  for rule in ('raw','number','date'):
   ledger=sqlite3.connect(':memory:');ledger.execute('create table imported(period integer, project text, event text, external integer, primary key(period,project,event)) strict')
   for n in range(1,7):
    for p in ['gw','ic']:
     base=folder(n,p,m);data=get(base/'result.json')['answer']['rows'];cat=get(base/'start.json')['inbox']
     assert len(data)==len(cat) and set(cat)=={x['event']for x in data}
     for x in data:
      k=x['event'];idx={i:utc for i,utc,_ in cat[k]}
      a=importable(ledger,n,p,k,x['external'],idx,rule)
      output.append(dict(n=n,p=p,m=m,rule=rule,event=k,raw=x['external'],used=a))
   assert ledger.execute('select count(*) from imported').fetchone()[0]==sum(x['used']!='REJECT'for x in output if x['m']==m and x['rule']==rule)
   ledger.close()
 # Reference is read only after all selections.
 for x in output:
  g=standards(x['p'],x['n'])[x['event']]
  x['expected']=g['external'];x['accepted']=int(x['used']==g['external'])
 csvsave('summary/import.csv',output)
 print(collections.Counter((x['m'],x['rule']) for x in output if not x['accepted']))
if __name__=='__main__':run()
