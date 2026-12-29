"""Development only. Keep scope bounded to the evidence of an earlier link's ownership."""
from followup import *
import hashlib
urls=lambda x:re.findall(r'lists\.apache\.org/thread/(\w+)',x['top'])
class Desk:
 def __init__(self,mode):
  self.mode=mode;self.known={};self.closed={};self.urls=set();self.owners={};self.by={};self.just=[]
 def choose(self,e,x):
  u=e['id'];r=e['round'];typ=e['type'];tags=route(e)
  if typ=='open':
   self.owners[r]=x['author'];return False
  if self.mode=='always':return True
  if self.mode=='auto':return False
  if self.mode=='flag':return bool(tags)
  if typ=='note'and not e['warnings']:return False
  if typ=='result' and e['warnings']==['alternative thread'] and not e['conflict']:
   links=urls(x);day=datekey(' '.join(x['top'].split()))
   if len(links)==2 and links[0]!=links[1]and day and day==e['day'] and x['author']==self.owners[r]:
    if self.mode=='local':return False
    prior=self.known.get(links[1])
    if prior and prior!=r and prior in self.closed and links[0]not in self.urls and self.owners[prior]==x['author']:
     self.just.append(dict(event=u,source=self.by[prior],confirmed=self.closed[prior],opening=prior,old=links[1]))
     return False
  return bool(tags)
 def learn(self,e,x,state):
  if self.mode!='history':return
  r=e['round'];t=e['type']
  if t=='result':
   links=urls(x);self.urls.update(links)
   if len(links)==1 and not e['warnings']and x['author']==self.owners[r]:
    url=links[0]
    self.known[url]=r if url not in self.known else None
    self.by[r]=e['id']
  if t=='announce'and r in self.by:
   statuses={k:state['board'][r+'/'+k]for k in e['candidates']}
   matches={k:stable(v)for k,v in e['candidates'].items()if statuses[k]=='LIVE'}
   if matches==e['public']and set(statuses.values())<=set(['LIVE','OUT'])and e['public']:
    self.closed[r]=e['id']
  if t in ('fix','yank','cancel','notice'):self.closed.pop(r,None)
def run(mode,method,dest=None):
 start=now();xs=list(rows());X={x['id']:x for x in xs};a=algos[method]();d=Desk(mode)
 used=[];patches=[];tokens=0;sec=0;cpu=0;output=0
 for e in checked(xs,stream):
  u=e['id'];x=X[u];b=now()
  if d.choose(e,x):
   digest=hashlib.sha256(question(e,a.state,X).encode()).hexdigest()
   receipt=read('results/S/'+u+'.json')
   assert receipt['key']==digest and not receipt['issue']
   p=edit(e,a.state,receipt['answer']);apply(a.state,p)
   q=receipt['bill'];used.append(u);tokens+=q['input']+q['output'];sec+=q['wall']
  else:p=a.step(e)
  d.learn(e,x,a.state)
  patches.append(p);cpu+=now()-b
  if dest:
   b=now()
   (dest/(u+'.json')).write_text(encode(a.state)+'\n'+encode(dict(cause=u,patch=p))+'\n')
   output+=now()-b
 cost=dict(cpu_ms=(now()-start)/1e6,action_ms=cpu/1e6,readout_ms=output/1e6)
 ref=read('audit/ref/expect.json')
 assert patches==[z['patch']for z in ref]
 return dict(ids=used,n=len(used),tokens=tokens,seconds=round(sec,4),explained=d.just,ok=len(patches),
    bytes=len(encode({k:v if not isinstance(v,set)else sorted(v)for k,v in vars(d).items()if k!='just'}).encode())),cost
def interventions():
 X={x['id']:x for x in rows()};es=list(checked(X.values(),stream));z=Compact();d=Desk('history')
 counts=collections.Counter()
 for e in es:
  u=e['id'];x=X[u]
  choose=d.choose(e,x)
  if e['type']=='result' and not choose and e['warnings']:
   for case in ('no_confirmation','unfamiliar_link','wrong_owner','same_first'):
    dd=copy.deepcopy(d);xx=x.copy()
    if case=='no_confirmation':dd.closed={}
    if case=='unfamiliar_link':xx['top']=x['top'].replace(urls(x)[1],'unmatched')
    if case=='wrong_owner':xx['author']='another'
    if case=='same_first':dd.urls.add(urls(x)[0])
    assert dd.choose(e,xx)
    counts[case]+=1
  z.step(e);d.learn(e,x,z.state)
 return dict(counts)
def main():
 info={};outcomes={}
 for m in ('G2','I+'):
  for mode in ('always','flag','action','history','local','auto'):
   q,_=run(mode,m)
   assert outcomes.setdefault(mode,q)==q
   print(m,mode,q['n'],q['tokens'],q['seconds'])
   if mode=='flag':assert q['tokens']==read('eval/routing.json')[m]['tokens']
 save('eval/selective.json',dict(arms=outcomes,probe=interventions()))
 if 'save'in sys.argv:
  series=collections.defaultdict(list);rng=random.Random(77)
  for i in range(12):
   seq=[(mode,m)for m in ('G2','I+')for mode in ('auto','history')]+[('always','G2')]
   rng.shuffle(seq)
   for mode,m in seq:
    with tempfile.TemporaryDirectory(dir=P/'check')as td:q,c=run(mode,m,Path(td))
    if i:series[mode+'_'+m].append(c)
  met={key:{k:values([r[k]for r in li])for k in li[0]}for key,li in series.items()}
  print(met);save('eval/route_time.json',dict(n=11,samples=series,timing=met))
if __name__=='__main__':main()
