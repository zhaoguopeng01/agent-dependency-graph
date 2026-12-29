"""CPU, write and query costs under the same requested complete files, fresh stores.
Full raw reprocessing included once. Cost includes audit-friendly journal of changed rows."""
from refine import *
import tempfile,gc,random
algos={**METHODS,'I+':Guarded}
def now():return time.process_time_ns()
def values(x):return dict(median=round(statistics.median(x),4),q1=round(statistics.quantiles(x,n=4)[0],4),q3=round(statistics.quantiles(x,n=4)[2],4))
def trial(m,es,dest=None):
 alg=algos[m];start=now();z=alg();end=now()
 init=(end-start);work=0;export=0;logged=0;total=0;size=0
 t0=time.perf_counter_ns()
 for e in es:
  a=now();p=z.step(e);b=now()
  # Whole three-table read and serialization is intentionally identical between methods.
  doc=encode(z.state);delta=encode({'cause':e['id'],'patch':p})
  c=now()
  if dest is not None:
   (dest/(e['id']+'.json')).write_text(doc+'\n'+delta+'\n')
  d=now()
  work+=(b-a);export+=(c-b);logged+=(d-c)
  total+=len(doc)+len(delta)+2
 assert all(ord(c)<128 for c in doc)
 return dict(init=init/1e6,update=work/1e6,export=export/1e6,write=logged/1e6,
  total=(init+work+export+logged)/1e6,wall=(time.perf_counter_ns()-t0+init)/1e6),dict(ops=dict(z.ops),calls=sum(z.ops.values()),extra_bytes=len(encode(z.data()).encode()),final_bytes=len(doc.encode()),total_bytes=total)
def bench(n=31):
 gc.collect()
 rng=random.Random(1021);res=collections.defaultdict(list);common=[];meta={}
 for j in range(n+1):
  a=now();xs=list(rows());b=now();es=list(feed(xs));c=now();_ = list(checked(xs));d=now()
  if j:common.append(dict(load=(b-a)/1e6,structure=(c-b)/1e6,checked_structure=(d-c)/1e6))
  order=list(algos);rng.shuffle(order)
  for m in order:
   with tempfile.TemporaryDirectory(dir=P/'check')as td:
    cost,sizes=trial(m,es,Path(td))
   if not j:continue
   assert meta.setdefault(m,sizes)==sizes
   cost['end_to_end']=cost['total']+common[-1]['load']+common[-1]['structure']
   res[m].append(cost)
 stats={m:{k:values([d[k]for d in li])for k in li[0]}for m,li in {**res,'common':common}.items()}
 paired={m:{k:values([a[k]-b[k]for a,b in zip(res['G2'],v)])for k in ('update','end_to_end')}for m,v in res.items()}
 out=dict(n=n,unit='ms',stats=stats,paired_G2_minus=paired,sizes=meta,samples=res,common=common)
 if sys.argv[1:] == ['save']:save('eval/timing.json',out)
 for m,q in stats.items():print(m,{k:v['median']for k,v in q.items()},meta.get(m,''))
 print('paired',paired)
if __name__=='__main__':bench()
