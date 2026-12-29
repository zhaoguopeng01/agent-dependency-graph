from sol import *
def gate(group,approve=False):
 es,jobs=inputs();bs=stages(es)
 ref=read('audit/ref/expect.json')
 assert [z['id'] for z in es]==[z['id']for z in ref]
 for m in METHODS:assert generate(es,m)[1]==ref
 for f,d in read('locks/mechanism.json').items():assert sha(f)==d
 part=[j for j in jobs if (j[0]['round']==es[0]['round']if group=='pilot' else bs[j[0]['id']]==int(group))]
 paths=['locks/mechanism.json','locks/sol.json','code/gate.py'];threads=set();errors=[];n=0
 for j in part:
  e,o,p,X=j
  x=job(j,False,'S')
  book=x['bill'];n+=book['input']+book['output']
  assert book['thread'] not in threads
  threads.add(book['thread'])
  folder=P/'calls'/x['key']
  paths.extend(str(f.relative_to(P))for f in folder.rglob('*')if f.is_file())
  paths.append('results/S/'+e['id']+'.json')
  if x['issue'] or x['patch']!=p:errors.append(e['id'])
  print(e['id'],x['issue'] or ('OK'if x['patch']==p else 'DIFF'),x['answer']['note'])
 v=dict(approved=True,group=group,jobs=len(part),tokens=n,errors=errors,files={f:sha(f)for f in paths})
 print(group,len(part),n,errors)
 if approve:save('check/'+group+'.json',v)
 if (P/'check'/f'{group}.json').exists():assert read('check/'+group+'.json')==v
if __name__=='__main__':gate(sys.argv[1],'pass'in sys.argv)
