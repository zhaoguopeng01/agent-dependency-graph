"""Streaming field-level source maintenance. No gold, future document IDs or assay-specific values."""
from ingest import *
import sys,math,time,statistics
sys.path.insert(0,str(P.parent/'C_P2_Django_reverse_v1'))
from links import g,t,v
from base import obj,txt,arr
M='SBLFG'
DATES=['2024-05-01','2024-05-16','2024-06-01','2024-06-16','2024-07-01','2024-07-16','2024-08-01']
def topics(s):
 gw=re.findall(r'(?i)\bS(\d{6})([a-z]+)\b',s)
 ic=re.findall(r'(?i)\b(?:IceCube|IC)[\s_-]*(?:Cascade[\s_-]*)?(\d{6})([a-z])\b',s)
 return sorted({('gw','S'+a+b.lower())for a,b in gw}|{('ic',a+b.upper())for a,b in ic})
def lines(x):return [s.strip()for s in x['body'].splitlines()if s.strip()]
def home(x,project):
 b=' '.join(lines(x))[:340].lower()
 if project=='gw':
  return bool(re.search(r'the ligo scientific collaboration.{0,100}kagra collaboration report|^we identified the .{0,65}candidate s\d+',b))
 return bool(re.search(r'\bicecube collaboration.{0,72}reports?\b',b[:180]))
def extract(x,p):
 # Extractive, including uncertainty and citations, never give final action codes.
 b=lines(x); out={}
 if not home(x,p):
  out['external']=[x['title']]
  return out
 for s in b:
  key=None
  if p=='gw':
   if re.search(r'no longer considered|retract|low.significance candidate|reduced significance|we identified the|trigger is no longer',s,re.I):key='status'
   elif re.search(r'90\s*%.{0,25}credible.{0,180}(?:deg|area)',s,re.I):key='map'
   elif re.search(r'classification.{0,220}(?:BBH|BNS|NSBH|Terrestrial)',s,re.I):key='class'
  else:
   if re.search(r'detected a |alert stream|retract|no longer considered',s,re.I):key='status'
   elif re.search(r'^(?:ra|dec)\b|direction refined',s,re.I):key='pos'
   elif re.search(r'p.value|2 days of data|two days of data|2 day time',s,re.I):key='extra'
   elif re.search(r'additional (?:track|muon|neutrino)',s,re.I):key='search'
  if key:out.setdefault(key,[]).append(s)
 if not out:out['other:'+x['id']]=b[:2]
 return out
def tokens(s):return re.findall('[a-z]+[0-9]+[a-z]*|[a-z]+|[0-9]+[a-z]*',s.lower())
class Search:
 def __init__(self):
  self.size=[0,0];self.lens={};self.post=[collections.defaultdict(dict)for _ in range(2)]
 def update(self,x):
  k=x['id'];self.lens[k]=[]
  for idx,field in enumerate(['title','body']):
   c=collections.Counter(tokens(x[field]));n=sum(c.values());self.size[idx]+=n;self.lens[k].append(n)
   for key,freq in c.items():self.post[idx][key][k]=freq
 def rank(self,query,ids=None):
  total=collections.Counter();n=len(self.lens)
  for idx,weight in enumerate([.8,.2]):
   scores=collections.Counter();mean=self.size[idx]/max(1,n)
   for term in sorted(set(tokens(query))):
    pairs=self.post[idx].get(term,{})
    for k,freq in pairs.items():
     if ids is not None and k not in ids:continue
     scores[k]+=math.log(1+(n-len(pairs)+.5)/(len(pairs)+.5))*2.2*freq/(freq+1.2*(.25+.75*self.lens[k][idx]/mean))
   maximum=max(scores.values(),default=1)
   for k,q in scores.items():total[k]+=weight*q/maximum
  return sorted(total,key=lambda i:(-total[i],-int(i)))
def roundrobin(per):
 found=set();a=[]
 for j in range(max(map(len,per),default=0)):
  for line in per:
   if len(line)>j and line[j]not in found:
    found.add(line[j]);a.append(line[j])
 return a
class Register:
 def __init__(self):
  self.entries={};self.streams={};self.role={};self.bm=Search()
  self.flat={};self.active={};self.links=[]
 def catalog(self,x):
  k=x['id'];self.entries[k]=x
  for p,o in topics(x['title']):
   self.streams.setdefault(p,{}).setdefault(o,[]).append(k)
 def label(self,x):
  self.role[x['id']]={p:home(x,p)for p,o in topics(x['title'])}
 def fragment(self,x):
  k=x['id']
  for p,o in topics(x['title']):
   self.flat.setdefault(p,{}).setdefault(o,{})[k]=extract(x,p)
 def merge(self,x):
  k=x['id']
  for p,o in topics(x['title']):
   a=self.active.setdefault(p,{}).setdefault(o,{})
   parts=self.flat[p][o][k]
   for attr in parts:
    if attr in a:self.links.append([p,o,attr,a[attr],k,'supersede'])
    a[attr]=k
   if 'status'in parts and re.search(r'no longer considered|retract', ' '.join(parts['status']),re.I):
    for f in ('map','class','pos','extra','search'):
     if f in a:self.links.append([p,o,f,a.pop(f),k,'disable'])
   for old in sorted(set(re.findall(r'(?i)(?:GCN(?: Circular)?|Circular)\s*#?\s*(\d{4,6})\b',x['body']))):
    if old in self.flat[p][o] and old!=k:self.links.append([p,o,'ref',old,k,'cites'])
 def push(self,x):
  self.catalog(x);self.bm.update(x);self.label(x);self.fragment(x);self.merge(x)
 def refresh(self,seq):
  for x in seq:self.push(x)
 def state(self):return dict(index=self.streams,role=self.role,flat=self.flat,active=self.active,links=self.links)
 def targets(self,p,n):
  return sorted(o for o,li in self.streams.get(p,{}).items()if self.entries[li[-1]]['utc']>=DATES[n-1])
 def head(self,k):
  x=self.entries[k];return [k,x['utc'][:19],x['title']]
 def inbox(self,p,n):
  return {o:[self.head(k)for k in self.streams[p][o]]for o in self.targets(p,n)}
 def selected(self,p,n,m):
  os=self.targets(p,n)
  if m=='S':return []
  sources=[]
  for o in os:
   li=self.streams[p][o]
   if m=='B':
    q=('IceCube-'if p=='ic'else '')+o+' '+self.entries[li[-1]]['title']
    ranks=self.bm.rank(q)
    # Exact event anchors are strong query terms. Prefer matches over other subjects.
    ranks.sort(key=lambda a:a not in li)
    sources.append([k for k in ranks if k in li or (o.lower() in (self.entries[k]['title']+' '+self.entries[k]['body']).lower())])
   elif m=='L':
    prime=[k for k in li if self.role[k][p]]
    ext=[k for k in li if not self.role[k][p]]
    sources.append(prime[-1:]+prime[:1]+ext[-1:])
   elif m in 'FG':
    if m=='F':ids=self.flat[p][o]
    else:ids={k:{a:lines for a,lines in item.items()if self.active[p][o].get(a)==k}for k,item in self.flat[p][o].items()}
    sources.append([fmt(dict(event=o,id=k,extract=item))for k,item in ids.items()if item])
   else:raise ValueError(m)
  if m in 'FG':return [json.loads(x)for x in roundrobin(sources)]
  return [self.entries[k]for k in roundrobin(sources)]
def series():
 d=get('data/asof.json')
 for n in range(1,7):
  yield n,[x for x in d if (n==1 or DATES[n-1]<=x['utc']) and x['utc']<DATES[n]]
if __name__=='__main__':
 z=Register()
 for n,seq in series():
  z.refresh(seq);print(n,len(seq),len(z.entries))
  for p in ('gw','ic'):
   print(p,len(z.targets(p,n)),t.count(z.inbox(p,n)),[t.count(z.selected(p,n,m))for m in 'LFG'])
