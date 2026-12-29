"""Faster shared parser. Development only. Changes limited to selection and a single scan for version claims."""
from feed import *
def stream(xs):
 starts={};owners={};ann={};seen={};people={};conf={};active={}
 for x in xs:
  u=x['id'];sub=x['subject'];s=sub.lower();th=x['thread']
  if th not in owners and th not in ann and not s.startswith(('[vote] airflow providers prepared on','[result][vote] airflow providers','[announce] apache airflow providers prepared','[announce] yanking ')):continue
  raw=x['top'];b=' '.join(raw.split());d=datekey(sub)
  kind='';drop=[];w=[];pub={};scope=[]
  if s.startswith('[vote] airflow providers prepared on'):
   assert d and d not in starts
   r=starts[d]=u;owners[r]=x['author'];people[r]=[u];seen[r]=links(raw)
   assert seen[r] and all('rc'in a for a in seen[r].values())
   kind='open';conf[r]={}
   for name,claim in re.findall(r'(?i)\b([\w.-]+)\s+provider\s+(\d+\.\d+\.\d+)',b):
    name=norm(name)
    if name in seen[r] and claim!=stable(seen[r][name]):conf[r][name]=claim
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
