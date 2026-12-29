"""Build source inventory and references. No model use. All data are passive text."""
from pathlib import Path
import json,hashlib,collections,re,datetime
from map_topics import getnotes
D=Path(__file__).resolve().parent
def read(path):
 return json.loads(Path(path).read_text())
def write(p,obj):
 p=Path(p)
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def verify_blob(p,gid,size):
 raw=p.read_bytes()
 assert size==len(raw) and hashlib.sha1(b'blob %d\x00'%len(raw)+raw).hexdigest()==gid,p
def topic_catalog():
 regs=read(D/'tc39_files.json')
 assert len(regs)==236
 files={};ex=[]
 for repo,path,gid,size in regs:
  stem=repo.split('/')[1]+'/'+path;p=D/'sources'/stem;verify_blob(p,gid,size)
  if repo.endswith('agendas'):
   mon=path.replace('/','-')[:7];key='G'+mon.replace('-','')
  else:
   mon=path.split('/')[1];m=re.search(r'[-_]([0-9]{1,2})[a-z]*\.md$',p.name)
   if not m:ex.append(path);continue
   key='N'+mon.replace('-','')+'_'+p.stem
  assert key not in files and re.fullmatch(r'20\d\d-\d\d',mon)
  files[key]=dict(path=stem,month=mon,bytes=size,lines=len(p.read_text().splitlines()),git=gid)
 return files,ex
def make():
 cat,ex=topic_catalog()
 for p in read(D/'registry_files.json'):
  verify_blob(D/'sources/proposals'/p['path'],p['sha'],p['size'])
 sections={a['id']:a for a in getnotes()}
 index={x['path']:k for k,x in cat.items()}
 assert len(sections)==1983
 tasks={};labels={}
 for l in (D/'tracks.tsv').read_text().splitlines():
  code,title,*items,cutoff=l.split('\t')
  t=dict(code=code,title=title,account='WG-'+hashlib.sha256(('desk-s2/v1/'+code).encode()).hexdigest()[:6].upper(),checkpoints=[])
  g=[]
  for item in items:
   name,pos,outcome=item.split(':');pos=int(pos);r=sections[name]
   doc=index['notes/'+r['f']];month=cat[doc]['month'];first=r['start'];end=r['end']
   assert first<pos<=end and r['raw'][pos-first].strip()
   assert outcome in ['H','1','2','2.7','3','4','3?','4?']
   if outcome=='H':action='WATCH'
   elif outcome.endswith('?'):action='CHECK'
   elif outcome=='4':action='RELEASE'
   else:action='REVIEW'
   g.append(dict(month=month,doc=doc,opening=first,closing=end,anchor=pos,outcome=outcome,action=action,
      section=r['head'],anchor_sha256=hashlib.sha256(r['raw'][pos-first].encode()).hexdigest()))
  assert len(g)==3 and g[0]['month']<g[1]['month']<g[2]['month']<=cutoff
  t['checkpoints']=[g[i]['month'] for i in (0,1)]+[cutoff]
  assert code not in tasks
  tasks[code]=t;labels[code]=g
 assert len(tasks)==24
 write(D/'meta/catalog.json',cat);write(D/'meta/tasks.json',tasks)
 write(D/'judge/tc.json',labels)
 write(D/'meta/not_used.json',dict(auxiliary=ex,reason='Only official dated agendas and dated daily plenary minutes. Omit tables of contents, README and compiled summaries.'))
 print('catalog',len(cat),sum(x['bytes'] for x in cat.values()),'topics',len(tasks),'events',sum(map(len,labels.values())))
 print('final labels',collections.Counter(v[-1]['outcome'] for v in labels.values()))
if __name__=='__main__': make()
