"""Public D archive, time-ordered incremental intake. Independent of gold files."""
from pathlib import Path
import json,re,sys,hashlib,collections,time,statistics
P=Path(__file__).resolve().parents[1]
D=P.parent/'D_历史依赖调查_v1'
FILES=[D/'results/airflow.jsonl',D/'results/batch3/new/airflow.jsonl']
def encode(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def read(f):return json.loads((P/f).read_text())
def save(f,x):
 f=P/f;f.parent.mkdir(parents=True,exist_ok=True)
 s=encode(x)+'\n'
 if f.exists():assert s==f.read_text(),f
 else:f.write_text(s)
def sha(f):return hashlib.sha256((P/f).read_bytes()).hexdigest()
def rows():
 for f in FILES:
  for line in f.read_text().splitlines():yield json.loads(line)
def norm(s):return re.sub('[-_.]+','-',s.strip().lower())
def stable(s):return re.sub(r'rc\d+$','',s)
def links(b):
 pairs=re.findall(r'(?i)https?://pypi\.org/project/apache-airflow-providers-([\w.-]+)/(\d+\.\d+\.\d+(?:rc\d+)?)',b)
 assert len(pairs)==len(dict(pairs))
 return {norm(k):v.lower()for k,v in pairs}
def datekey(s):
 m=re.search(r'\b([A-Z][a-z]+ \d+, 20\d\d)',s)
 return m[1] if m else ''
def near(a,b):
 if len(a)<len(b):a,b=b,a
 if len(a)==len(b):return sum(q!=w for q,w in zip(a,b))==1
 return len(a)==len(b)+1 and any(a[:i]+a[i+1:]==b for i in range(len(a)))
def excludes(b,pool,w):
 found=[]
 for m in re.finditer(r'(?i)(?:^|[.?!]\s+)\s*([-\w, ]+(?:\.[-\w,]+[-\w, ]*)*?)\s+(?:are|is|has been|have been|will be)\s+excluded\b',b):
  sub=re.split(r'\b(?:for|the following)\s+',m[1].lower())[-1]
  for s in re.split(r'\s+|,',sub):
   n=norm(s)
   if n in ('provider','providers','and','','the','as','they'):continue
   if n in pool:found.append(n)
   else:
    a=[q for q in pool if near(n,q)]
    if len(a)==1:found.extend(a);w.append('alias '+n+'->'+a[0])
    else:w.append('unknown '+n)
 return sorted(set(found))
def feed(xs):
 starts={};owners={};ann={};seen={};people={};conf={};active={}
 for x in xs:
  u=x['id'];sub=x['subject'];s=sub.lower();th=x['thread']
  raw=x['top'];b=' '.join(raw.split());d=datekey(sub)
  kind='';drop=[];w=[];pub={};scope=[]
  if s.startswith('[vote] airflow providers prepared on'):
   assert d and d not in starts
   r=starts[d]=u;owners[r]=x['author'];people[r]=[u];seen[r]=links(raw)
   assert seen[r] and all('rc'in a for a in seen[r].values())
   kind='open';conf[r]={}
   for name,v in seen[r].items():
    for claim in re.findall(r'(?i)\b'+re.escape(name)+r'\s+provider\s+(\d+\.\d+\.\d+)',b):
     if claim!=stable(v):conf[r][name]=claim
   scope=sorted(seen[r])
  elif th in owners:
   r=th;people[r].append(u)
   if x['author']!=owners[r]:continue
   drop=excludes(b,seen[r],w)
   if re.search(r'(?i)\bvote is cancel+ed',b):kind='cancel';scope=sorted(seen[r])
   elif drop:kind='notice';scope=drop
   else:kind='note'
  elif s.startswith('[result][vote] airflow providers'):
   r=starts[d];people[r].append(u)
   if datekey(b) and datekey(b)!=d:w.append('body date '+datekey(b))
   if len(set(re.findall(r'lists.apache.org/thread/\w+',b)))>1:w.append('alternative thread')
   assert 'have been accepted' in b
   kind='result';drop=excludes(' '.join(re.sub(r'\n\s*\n','. ',raw).split()),seen[r],w);scope=sorted(seen[r])
  elif s.startswith('[announce] apache airflow providers prepared'):
   r=starts[d];people[r].append(u);ann[u]=r
   kind='announce';pub=links(raw);scope=sorted(pub)
  elif th in ann and links(raw) and re.search(r'correct|right link',b,re.I):
   r=ann[th];people[r].append(u);kind='fix';pub=links(raw);scope=sorted(pub)
  elif m:=re.search(r'^\[announce\] yanking ([\w.-]+) provider ([0-9.]+)',s):
   pkg,v=m.groups();pkg=norm(pkg);r=active[(pkg,v)];kind='yank';scope=[pkg];people[r].append(u)
  else:continue
  assert set(scope)<=set(seen[r]),(u,scope)
  for name,version in pub.items():active[(name,version)]=r
  yield dict(id=u,utc=x['ts'],round=r,day=d,type=kind,scope=scope,excluded=drop,public=pub,
    warnings=w,conflict=conf[r],history=people[r][:],candidates=seen[r])
def batch(e):
 r=e['round']
 d=e['utc'][:7] if e['type']=='open' else None
 return 1 if d<='2025-02' else 2 if d<='2025-04' else 3 if d<='2025-07' else 4
def stages(es):
 bs={e['round']:batch(e)for e in es if e['type']=='open'}
 return {e['id']:bs[e['round']]for e in es}
if __name__=='__main__':
 xs=list(rows());es=list(feed(xs))
 assert [x['ts']for x in xs]==sorted(x['ts']for x in xs)
 z=stages(es)
 print(len(xs),len(es),collections.Counter(e['type']for e in es))
 for e in es:
  if e['type']in ('result','notice','cancel','note','fix','yank'):
   print(z[e['id']],e['id'],e['type'],len(e['scope']),e['excluded'],e['warnings'],e['conflict'])
