"""Same public reader, for one assigned context. Only the requested turns are shown."""
from pathlib import Path
import re,sys,json,time,hashlib
role=Path.cwd()
op,*args=sys.argv[1:]
data=json.loads((role/'input.json').read_text())
p=data['packet']
w='files' in p
if w: docs={Path(k).stem:(k,v,'') for k,v in p['files'].items()}
else: docs={k:(v['path'],v['text'] or '',v['kind']) for k,v in p['evidence'].items()}
def show():
 if op=='start':
  print(data['instructions']);print(p['task'])
  if w:
   print('本班新增',*data['new']);print('上期稿'); print(data['history'][-1] if data['history'] else '无')
   if data.get('notes'): print('本期复核建议，须自行判断');print(*data['notes'],sep='\n')
  else:
   print('规则',json.dumps(p.get('rules'),ensure_ascii=False));print('变化',p.get('changes'));print('不全',p.get('incomplete',False))
   for r in p['items']:
    print(r['id'],r['text'].strip(),r.get('constraint'),','.join('%s[%s-%s]'%(o.get('evidence'),o['first'],o['last']) for o in r.get('declared',[])))
 elif op=='history' and w:print(*data['history'],sep='\n---\n')
 elif op=='meta': print(json.dumps({k:v for k,v in p.items() if k not in ['files','evidence']},ensure_ascii=False))
 elif op in ('list','new','find'):
  for key,(name,s,kind) in docs.items():
   if op=='new' and key not in data['new']: continue
   if op=='find':
    for i,line in enumerate(s.splitlines(),1):
     if re.search(args[0],line,re.I): print(key,kind,i,line)
   else:print(key,kind,s.partition('\n')[0])
 elif op=='doc':
  for a in args:
   key,_,span=a.partition(':'); name,s,kind=docs[key]
   print(key,name,kind)
   lo,hi=map(int,span.split('-')) if span else (1,10**6)
   for i,line in enumerate(s.splitlines(),1):
    if lo<=i<=hi: print(str(i)+'|'+line)
 else:raise ValueError('start, list, new, history (writer), meta, find REGEX, doc ID[:a-b] ...')
import io,contextlib
with contextlib.redirect_stdout(b:=io.StringIO()):show()
resp=b.getvalue()
with open('reads.jsonl','a') as f:f.write(json.dumps(dict(time=time.time(),cmd=sys.argv[1:],result=resp),ensure_ascii=False)+'\n')
sys.stdout.write(resp)
