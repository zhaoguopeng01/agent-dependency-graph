from sol import *
from refine import Guarded
import csv,io
def csvout(f,table):
 b=io.StringIO();w=csv.DictWriter(b,fieldnames=list(table[0]),lineterminator='\n')
 w.writeheader();w.writerows(table)
 a=P/f;txt='\ufeff'+b.getvalue()
 if a.exists():assert a.read_text()==txt
 else:a.write_text(txt)
def keyed(p,k):
 return {(f,key):v for f,changes in p.items()for key,v in changes.items()if key.split('/')[-1]==k}
def audit():
 X={x['id']:x for x in rows()};es,jobs=inputs();order=stages(es)
 R=read('audit/ref/expect.json')
 ready={r['start']:r for r in read('audit/ref/gold.json')['rounds']}
 checked={};emitter=Compact()
 for m,Cls in {**METHODS,'I+':Guarded}.items():
  z=Cls();path=[]
  for e,gold in zip(es,R,strict=True):
   p=z.step(e);path.append({'id':e['id'],'round':e['round'],'patch':p})
   assert path[-1]==gold,(e['id'],m)
  checked[m]=dict(state=z.state,ops=dict(z.ops))
  save('results/'+m+'.json',path)
 save('eval/object_results.json',checked)
 sums={};files=[];records=[];proofs=[];calls={};primary=[];census=[];refs=blank()
 old=blank();rolling=blank();roll_errors=[];last={};journ=[];gatecases=[]
 for e,gold in zip(es,R):
  u=e['id'];r=e['round'];kind=e['type'];c=e['candidates'];target=emitter.step(e)
  assert target==gold['patch']
  assert c==ready[r]['candidates']
  assert X[u]['ts']==e['utc']
  if kind in ('announce','fix'):
   assert e['public']==ready[r]['announced' if kind=='announce' else 'corrected']
  if kind=='result':assert set(e['excluded'])==set(ready[r]['excluded'])
  if kind=='open':last[r]=c
  data={'group':order[u],'id':u,'round':r,'utc':e['utc'],'kind':kind,'n':len(c)}
  issue='';note='';bill={};cost=0;wall=0
  if kind=='open':
   patch={'board':{r+'/'+k:'DRAFT'for k in c},'live':{},'todo':{}}
   carry=patch
  else:
   doc=read('results/S/'+u+'.json');patch=doc['patch'];bill=doc['bill'];issue=doc['issue']
   assert bill['thread'] not in calls and bill['window']==475000
   calls[bill['thread']]=bill;note=doc['answer']['note'];cost=bill['input']+bill['output'];wall=bill['wall']
   # Reconstruct the exact transmitted question with only rows that had arrived by that point.
   at={k:z for k,z in X.items()if z['j']<=X[u]['j']}
   arrived=list(feed(at.values()))[-1];assert arrived==e
   assert doc['key']==hashlib.sha256(question(arrived,old,at).encode()).hexdigest()
   if question(e,old,X)!=question(e,rolling,X):
    doc=read('results/rolling/'+u+'.json')
    assert doc['key']==hashlib.sha256(question(arrived,rolling,at).encode()).hexdigest()
   carry=edit(e,rolling,doc['answer']) if not doc['issue'] else blank()
  apply(rolling,carry)
  before={f:d.copy()for f,d in old.items()}
  apply(old,target)
  for f,changes in target.items():
   for k,v0 in changes.items():refs[f][k]=u
  if rolling!=old:roll_errors.append(u)
  cloned={f:d.copy()for f,d in before.items()};apply(cloned,patch)
  changed=bad=miss=wrong=harm=0
  for k in c:
   true=keyed(target,k);got=keyed(patch,k);changed+=bool(true)
   bad+=true!=got;miss+=bool(set(true)-set(got));wrong+=any(true[a]!=got[a] for a in set(true)&set(got))
   harm+=bool(set(got)-set(true))
  touched={k.split('/')[-1]for d in target.values()for k in d}
  assert touched<=c.keys() and changed==len(touched)
  assert (cloned==old)==(not bad)
  files.append({**data,'board':len(target['board']),'live':len(target['live']),'todo':len(target['todo']),
   'changed':changed,'unchanged':len(c)-changed,'miss':miss,'distort':wrong,'damage':harm,'bad_packages':bad,
   'local_ok':int(not bad and not issue),'rolling_ok':int(rolling==old),'tokens':cost,'wait':wall,'issue':issue,'note':note})
  if kind=='result':
   # Outcome is evaluated against later *observed* announcement, never used to construct the answer.
   actual=ready[r]['confirmed']
   for name,state in [('G2',old),('S',cloned)]:
    proposed={k:stable(v0)for k,v0 in c.items() if state['board'][r+'/'+k]=='READY'}
    check=[k for k in c if state['board'][r+'/'+k]=='CHECK']
    primary.append(dict(id=u,round=r,method=name,ready=len(proposed),hold=' '.join(check),actual=len(actual),
       extra=sum(actual.get(k)!=v0 for k,v0 in proposed.items()),missing=len(actual.keys()-proposed.keys()),
       full=int(actual==proposed),status_ok=int(actual.keys()==proposed.keys()|set(check) and all(actual[k]==v0 for k,v0 in proposed.items()))))
  for f,changes in target.items():
   for k,v0 in changes.items():
    proofs.append({**data,'file':f,'key':k,'was':before[f].get(k),'now':v0,'source':X[u]['file']+'#'+str(X[u]['line'])})
  # The audit copy keeps source ids, projections and values, in arrival order.
  journ.append(dict(id=u,source=[X[u]['file'],X[u]['line'],X[u]['body_sha']],opening=r,seen=e['history'],warnings=e['warnings'],patch=target))
  if u in ('F22365','F22465','F23176','F23298','F23362','F23976','F23982','F24338','F24479','F24661','F24887'):
   save('results/examples/'+u+'.json',{'tables':old,'sources':refs})
  if kind=='open':continue
  for k in c:
   p=keyed(target,k)
   records.append([u,k,bool(p)])
  if kind=='note' or not any(target.values()):gatecases.append(u)
 save('results/G2_journal.json',journ);save('results/S_final.json',rolling)
 for m,doc in checked.items():assert doc['state']==old
 for f,d in old.items():
  if f=='board':
   tab=[]
   for k,v0 in d.items():
    r,name=k.split('/');a=last[r][name]
    tab.append(dict(round=r,provider=name,candidate=a,status=v0,version=stable(a)if v0 in ('READY','LIVE')else '',source=refs[f][k]))
  else:tab=[dict(provider=k,round=v0.split('/')[0],value=v0.split('/')[1],source=refs[f][k])for k,v0 in sorted(d.items())]
  csvout('results/'+f+'.csv',tab)
 csvout('eval/duties.csv',files);csvout('eval/deltas.csv',proofs);csvout('eval/before_announcement.csv',primary)
 non=[x for x in files if x['kind']!='open']
 out=dict(sources=len(X),waves=len(ready),calls=len(calls),steps=len(files),cases=len(records),unchanged=sum(not a[2]for a in records),
  localwrong=[x['id']for x in non if not x['local_ok']],rollingerrors=roll_errors,
  mixed=sum(0<x['changed']<x['n']for x in non),allchanged=sum(x['changed']==x['n']for x in non),empty=gatecases,
  sums={k:round(sum(x[k]for x in non),4)for k in 'board live todo changed unchanged miss distort damage bad_packages tokens wait'.split()},
  fees={k:sum(q[k]for q in calls.values())for k in ('input','output','cached','reason','retries')},
  pre={m:{k:sum(x[k]for x in primary if x['method']==m)for k in ('ready','actual','extra','missing','full','status_ok')}for m in ('G2','S')},
  prepended=sum(x['kind']=='open'for x in files),invalid=[x['id']for x in non if x['issue']])
 save('eval/summary.json',out);print(out)
if __name__=='__main__':audit()
