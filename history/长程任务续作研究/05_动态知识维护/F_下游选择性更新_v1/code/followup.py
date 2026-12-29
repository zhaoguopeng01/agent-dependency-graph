"""Additional cost and risk routing, all previous records preserved."""
from stream import stream
from cost import *
from sol import question,edit
def route(e):
 reason=[]
 if e['type'] in ('cancel','fix','yank'):reason.append(e['type'])
 if e['warnings']:reason.append('warning')
 if e['conflict']:reason.append('conflict')
 return reason
def hybrid():
 xs=list(rows());X={x['id']:x for x in xs}
 es=list(checked(xs,stream));assert es==list(feed(xs))
 assert encode(es)==encode(list(stream(xs)))
 ref=read('audit/ref/expect.json');roll={}
 for name in ['I+','G2']:
  a=algos[name]();uses=[];saved={};pre=blank()
  for e,d in zip(es,ref,strict=True):
   assert a.state==pre
   u=e['id'];rq=route(e)
   if e['type']=='open' or not rq:
    p=a.step(e)
   else:
    x=read('results/S/'+u+'.json')
    digest=hashlib.sha256(question(e,a.state,X).encode()).hexdigest()
    assert digest==x['key'] and not x['issue']
    p=edit(e,a.state,x['answer']);apply(a.state,p)
    q=x['bill'];uses.append(dict(id=u,reasons=rq,tokens=q['input']+q['output'],seconds=q['wall']))
   apply(pre,d['patch'])
   assert a.state==pre and p==d['patch']
   saved[u]=p
  roll[name]=dict(triggered=uses,n=len(uses),tokens=sum(y['tokens']for y in uses),
    wait=round(sum(y['seconds']for y in uses),4),snapshots=len(saved),patch_digest=hashlib.sha256(encode(saved).encode()).hexdigest())
 assert roll['I+']==roll['G2']
 save('eval/routing.json',roll);print(roll['G2'])
def measure(n=25):
 # Same order-balanced processing. Common input for every method and the same disk target format as the initial pricing.
 rng=random.Random(23153);times=collections.defaultdict(list);shared=[];meta={}
 for j in range(n+1):
  a=now();xs=list(rows());loadms=(now()-a)/1e6
  fns=[feed,stream,lambda x:checked(x,stream)];order=[0,1,2];rng.shuffle(order)
  samples={};costs={}
  for idx in order:
   t0=now();samples[idx]=list(fns[idx](xs));costs[idx]=(now()-t0)/1e6
  assert samples[0]==samples[1]==samples[2]
  if j:shared.append(dict(load=loadms,old=costs[0],quick=costs[1],safe=costs[2]))
  order=list(algos);rng.shuffle(order)
  for m in order:
   with tempfile.TemporaryDirectory(dir=P/'check')as td:
    cost,sizes=trial(m,samples[2],Path(td))
   if not j:continue
   assert meta.setdefault(m,sizes)==sizes
   for k in ('old','quick','safe'):cost[k]=cost['total']+loadms+shared[-1][k]
   times[m].append(cost)
 summary={m:{k:values([d[k]for d in v])for k in v[0]}for m,v in {**times,'common':shared}.items()}
 paired={m:{k:values([a[k]-b[k]for a,b in zip(times['G2'],v)])for k in ('update','safe')}for m,v in times.items()}
 print(summary['common'])
 for m in algos:print(m,{k:v['median']for k,v in summary[m].items()})
 if 'save'in sys.argv:save('eval/fast_timing.json',dict(n=n,samples=times,common=shared,sizes=meta,stats=summary,paired_G2_minus=paired))
if __name__=='__main__':
 hybrid()
 if 'time' in sys.argv:measure()
