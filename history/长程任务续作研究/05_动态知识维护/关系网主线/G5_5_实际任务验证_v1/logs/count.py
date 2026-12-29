"""Account per-role requested data, not inferred provider usage."""
import os,sys
from pathlib import Path
import tiktoken,json,hashlib,collections,re
base=Path(__file__).resolve().parents[1]
os.environ['TIKTOKEN_CACHE_DIR']=str(base.parents[1]/'论文实验线/离线接入_v4/.local/cache/bpe')
enc=tiktoken.get_encoding('o200k_base')
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def toks(s):return len(enc.encode_ordinary(s))
def load(p):return json.loads(p.read_text())
def group(d):
 row={};opened=collections.defaultdict(set)
 data=load(d/'input.json')
 r=load(d/'receipt.json')
 for k,p in [('input','input.json'),('answer','answer.tsv'),('views','reads.jsonl')]: assert r[k]==h(d/p)
 q=[json.loads(s) for s in (d/'reads.jsonl').read_text().splitlines()]
 if d.name=='write':
  docs=data['packet']['files']
  for turn in q:
   args=turn['cmd']
   if args[0]=='doc':
    for term in args[1:]:
     num,_,span=term.partition(':')
     f='inputs/'+num+'.txt'
     lo,hi=map(int,span.split('-')) if span else (1,len(docs[f].splitlines()))
     opened[f].update(range(lo,hi+1))
   if args[0]=='find':
    for l in turn['result'].splitlines():
     m=re.match(r'(\d+)\s+(\d+) ',l)
     if m:opened['inputs/'+m[1]+'.txt'].add(int(m[2]))
   if args[0] in ['list','new']:
    for l in turn['result'].splitlines():
     if l.split(' ')[0].isdigit():opened['inputs/'+l.split(' ')[0]+'.txt'].add(1)
  a=load(d.parent/'draft.json')
  claims=a['text'].splitlines()
  assert a['text']==(d.parent/'record.md').read_text()
  total=0;miss=[]
  for u in a['uses']:
   for o in u['origins']:
    total+=1
    missing=[i for i in range(o['first'],o['last']+1) if docs[o['path']].splitlines()[i-1].strip() and i not in opened[o['path']]]
    if missing:miss.append([u['first'],o['path'],missing])
  row.update(rows=len(claims),decl=len(a['uses']),origins=total,not_opened=miss,unlinked=[i for i in range(1,len(claims)+1) if i not in [u['first'] for u in a['uses']]])
 row.update(requests=len(q),start=float((d/'READY').read_text()),finish=r['at'],sec=round(r['at']-float((d/'READY').read_text()),2),input_file_bytes=(d/'input.json').stat().st_size,input_file_tokens=toks((d/'input.json').read_text()),read_bytes=sum(len(i['result'].encode()) for i in q),read_tokens=sum(toks(i['result']) for i in q),query_tokens=sum(toks(' '.join(i['cmd'])) for i in q),answer_tokens=toks((d/'answer.tsv').read_text()),answer_bytes=(d/'answer.tsv').stat().st_size)
 row['visible']=row['read_tokens']+row['query_tokens']+row['answer_tokens']
 return row
def account(arm,n,area='live'):
 d=base/'run'/area/arm/str(n)
 first=load(d/'scope.json');last=load(d/'end.json')
 roles={k:group(d/k) for k in ('action','basis','write') if (d/k).is_dir()}
 out=dict(roles=roles,visible=sum(r['visible'] for r in roles.values()),state_bytes=last['state'],wall=round(last['time'][0]-first['start'][0],2),cpu=round(last['time'][1]-first['start'][1],4),source_count=len(first['files']),deliver_bytes=sum((d.parent/str(j)/'record.md').stat().st_size for j in range(1,n+1)))
 if arm=='G':
  inspect=load(d/'inspect.json');draft=load(d/'draft.json')
  assert len(inspect['uses'])==len(draft['uses'])
  assert all([(o['path'],o['first'],o['last']) for o in u['origins']]==[(o['path'],o['first'],o['last']) for o in t['origins']] and u['first']==t['first'] for u,t in zip(inspect['uses'],draft['uses']))
  plan=load(d/'plan.json');out['plan']=plan['stats']
  if n>1:
   advice=load(d/'advice.json')
   assert load(d/'action/input.json')['packet']==plan['packets'][0]
   assert sum(1 for x in plan['packets'][0]['changes'] if x['kind']=='added')==len(first['new'])
   out['queues']={k:len(v) for k,v in advice['queues'].items()}
   assert advice['requests']==len(roles)-1
   if 'basis' in roles:
    b=load(d/'basis/input.json')['packet'];a=load(d/'action/input.json')['packet']
    keep={row.split('|')[0].strip() for row in (d/'action/answer.tsv').read_text().splitlines() if row.split('|')[1].strip() in ('keep','replace')}
    assert b=={**a,'items':[i for i in a['items'] if i['id'] in keep]}
 return out
if __name__=='__main__':
 name,limit=sys.argv[1:];report={}
 for arm in ['G','R'] if name=='live' else ['G']:
  report[arm]=[]
  for n in range(1,int(limit)+1):
   row=account(arm,n,name)
   report[arm].append(row);w=row['roles']['write']
   print(arm,n,row['visible'],w['rows'],w['decl'],w['origins'],len(w['not_opened']),row.get('queues'))
 dst=base/'logs'/f'cost-{name}-{limit}.json'
 if dst.exists():assert report==load(dst)
 else:dst.write_text(json.dumps(report,indent=1,ensure_ascii=False))
