"""No reference table or labels. Dependencies are installed only on first observation."""
from feed import *
def blank():return dict(board={},live={},todo={})
def diff(a,b):
 return {f:{k:b[f].get(k)for k in sorted(a[f].keys()|b[f].keys()) if a[f].get(k)!=b[f].get(k)} for f in a}
def apply(a,p):
 for f,c in p.items():
  for k,v in c.items():
   if v is None:a[f].pop(k,None)
   else:a[f][k]=v
def board(e,k,old):
 t=e['type']
 if t=='open':return 'DRAFT'
 if t=='cancel':return 'CANCEL'
 if t in ('result','notice'):
  if k in e['excluded']:return 'OUT'
  if t=='result' and old=='DRAFT':return 'CHECK' if k in e['conflict'] else 'READY'
 if t in ('announce','fix') and (old=='READY' or (old=='CHECK' and t=='fix')):
  if e['public'].get(k)==stable(e['candidates'][k]):return 'LIVE'
 return old
def pin(e,k,b,l):
 r=e['round'];tag=r+'/'+stable(e['candidates'][k])
 if e['type']=='yank' and l==tag:return None
 if e['type']in('announce','fix')and b=='LIVE':return tag
 return l
def pending(e,k,b,l,q):
 r=e['round']
 if e['type']=='yank':return r+'/YANK'
 if b in ('OUT','CANCEL','CHECK'):return r+'/'+b
 if b=='LIVE' and l and l.startswith(r+'/'):return None
 return q
class Base:
 def __init__(self):
  self.state=blank();self.ops=collections.Counter();self.last=blank()
 def put(self,f,k,v):
  if self.state[f].get(k)==v:return False
  if v is None:self.state[f].pop(k,None)
  else:self.state[f][k]=v
  self.last[f][k]=v
  return True
 def data(self):return {}
class Replay(Base):
 """K. Per-package history index. Never reevaluate unrelated packages."""
 def __init__(self):
  super().__init__();self.hist=collections.defaultdict(list)
 def data(self):return {k:[e['id'] for e in h] for k,h in self.hist.items()}
 def step(self,cur):
  self.last=blank()
  for k in cur['scope']:
   h=self.hist[k];h.append(cur)
   seen={};l=q=None
   for e in h:
    r=e['round'];b=board(e,k,seen.get(r));seen[r]=b
    l=pin(e,k,b,l);q=pending(e,k,b,l,q)
   for f in self.state:self.ops[f]+=len(h)
   self.put('board',cur['round']+'/'+k,b);self.put('live',k,l);self.put('todo',k,q)
  return self.last
class Direct(Base):
 """I. Keyed upserts, no persistent edge index, same functions."""
 def step(self,e):
  self.last=blank()
  for k in e['scope']:
   root=e['round']+'/'+k
   b=board(e,k,self.state['board'].get(root))
   l=pin(e,k,b,self.state['live'].get(k))
   q=pending(e,k,b,l,self.state['todo'].get(k))
   self.put('board',root,b);self.put('live',k,l);self.put('todo',k,q)
  for f in self.state:self.ops[f]+=len(e['scope'])
  return self.last
class Graph(Base):
 """G. Event to artifact dependencies. Never erase a prior edge by package name."""
 def __init__(self):
  super().__init__();self.rev={}
 def data(self):return self.rev
 def install(self,r,names):
  self.rev[r]=[]
  for k in names:
   a=r+'/'+k;self.rev[r].append(a)
   self.rev[a]=['live/'+k,'todo/'+k]
   self.rev['live/'+k]=['todo/'+k]
 def step(self,e):
  self.last=blank();r=e['round'];t=e['type']
  if t=='open':self.install(r,e['scope'])
  wave=self.rev[r] if t in ('open','result','cancel')else [r+'/'+k for k in e['scope']]
  for a in wave:
   k=a.split('/',1)[1]
   if t=='yank':
    queue=self.rev[a]
    b=self.state['board'][a]
   else:
    self.ops['board']+=1;b=board(e,k,self.state['board'].get(a))
    if not self.put('board',a,b):continue
    if b=='LIVE':queue=self.rev[a][:1]
    elif b in ('OUT','CANCEL','CHECK'):queue=self.rev[a][1:]
    else:continue
   l=self.state['live'].get(k)
   queue=list(queue)
   while queue:
    node=queue.pop(0);f,name=node.split('/',1);assert name==k
    self.ops[f]+=1
    if f=='live':
     l=pin(e,k,b,l)
     if self.put(f,k,l):
      queue.extend(j for j in self.rev[node]if j not in queue)
    else:self.put(f,k,pending(e,k,b,l,self.state[f].get(k)))
  return self.last
class Compact(Base):
 """G2. Share the dependency pattern for all instances of the same file schema.
 No per-row string graph. Only read the followup key when a replacement could close it."""
 arcs={'DRAFT':(), 'READY':(), 'CHECK':('todo',),'CANCEL':('todo',),'OUT':('todo',),
       'LIVE':('live',),'YANK':('live','todo')}
 def data(self):return self.arcs
 def step(self,e):
  self.last=blank();r=e['round'];s=self.state;revoked=e['type']=='yank'
  for k in e['scope']:
   a=r+'/'+k
   if revoked:b=s['board'][a];route=self.arcs['YANK']
   else:
    self.ops['board']+=1;b=board(e,k,s['board'].get(a))
    if not self.put('board',a,b):continue
    route=self.arcs[b]
   if not route:continue
   l=s['live'].get(k)
   if route[0]=='live':
    self.ops['live']+=1;l=pin(e,k,b,l)
    changed=self.put('live',k,l)
    if not revoked and (not changed or k not in s['todo']):continue
   self.ops['todo']+=1;self.put('todo',k,pending(e,k,b,l,s['todo'].get(k)))
  return self.last
METHODS={'K':Replay,'I':Direct,'G':Graph,'G2':Compact}
def generate(es,m):
 z=METHODS[m]();orders=[]
 for e in es:
  p=z.step(e)
  orders.append(dict(id=e['id'],round=e['round'],patch=p))
 return z,orders
if __name__=='__main__':
 es=list(feed(rows()))
 for m in METHODS:
  z,a=generate(es,m)
  print(m,len(a),z.ops,len(encode(z.data())),[len(t) for t in z.state.values()])
  if m=='K':ref=a
  else:
   for x,y in zip(ref,a):assert x==y,(x,y)
