"""No new inference. Test when a materialized view can be replaced by on-demand reduction."""
from audit_e import *
clock=time.process_time_ns
def reduce_now(z,p,n):
 targets=z.targets(p,n);sources=[]
 for k in targets:
  parts={};current={}
  for i in z.streams[p][k]:
   f=extract(z.entries[i],p)
   parts[i]=f
   for attr in f:current[attr]=i
   if 'status'in f and re.search(r'no longer considered|retract',' '.join(f['status']),re.I):
    for attr in ('map','class','pos','extra','search'):current.pop(attr,None)
  groups=[]
  for i,item in parts.items():
   present={a:paragraphs for a,paragraphs in item.items()if current.get(a)==i}
   if present:groups.append(fmt(dict(event=k,id=i,extract=present)))
  sources.append(groups)
 return [json.loads(x)for x in roundrobin(sources)]
def measure(save=False):
 z=Register();out=[];price=[];repop=[];changes=[]
 index=[]
 for n,new in series():
  meta=dict(n=n,added=len(new));before=json.loads(fmt(z.active))
  for x in new:
   for f in [z.catalog,z.bm.update,z.label,z.fragment,z.merge]:
    name='cpu_'+f.__name__;now=clock();f(x)
    meta[name]=meta.get(name,0)+(clock()-now)/1e6
  index.extend(new)
  start=clock();complete=Register()
  for x in index:
   complete.catalog(x);complete.label(x);complete.fragment(x);complete.merge(x)
  meta['rebuild_no_bm']=(clock()-start)/1e6
  assert z.state()==complete.state()
  for p in ['gw','ic']:
   for o in z.targets(p,n):
    ids=z.streams[p][o]
    prv=before.get(p,{}).get(o,{})
    cur=z.active[p][o]
    updates=[k for k in set(prv)|set(cur) if prv.get(k)!=cur.get(k)]
    changes.append(dict(n=n,p=p,event=o,prior=int(bool(prv)),older=sum(z.entries[k]['utc']<DATES[n-1] for k in ids),
     added=sum(z.entries[k]['utc']>=DATES[n-1] for k in ids),changed=' '.join(sorted(updates)),carried=' '.join(sorted(set(cur)-set(updates))),sources=fmt(cur),prior_sources=fmt(prv)))
  store=z.state()
  if save:dump(f'bench/state{n}.json',store)
  meta.update({key+'_bytes':len(fmt(d).encode())for key,d in store.items()})
  meta['search_bytes']=len(fmt([z.bm.post,z.bm.size,z.bm.lens]).encode())
  meta['archive_bytes']=len(fmt(index).encode())
  meta.update(total=len(z.entries),links=len(z.links))
  for p in ['gw','ic']:
   t0=clock();y=reduce_now(z,p,n);meta['Q_'+p]=(clock()-t0)/1e6
   for m in 'SBLFG':
    start=clock();u=z.selected(p,n,m);meta[m+'_'+p]=(clock()-start)/1e6
    if m=='G':
     assert fmt(y)==fmt(u)==fmt(complete.selected(p,n,'G'))
     keys=z.targets(p,n)
     # Rebuilding the actual displayed packet is checked separately for each observed handover.
     inp=folder(n,p,'G')/'start.json'
     if save and inp.exists():
      x=get(inp);assert x['evidence']==u and not x['more']
     repop.append(dict(n=n,p=p,targets=len(keys),history=sum(len(z.streams[p][key])for key in keys),documents=len(u),digest=h(fmt(y).encode()),event_only=h(fmt(y).encode())==h(fmt(u).encode())))
  out.append(meta)
 if save:
  csvsave('bench/transitions.csv',changes);csvsave('bench/equivalent.csv',repop)
  print('same',len(repop),'states',len(changes),'active older',sum(bool(x['prior'])for x in changes))
 return out
def bench():
 a=measure(True);start=clock();trials=[measure()for _ in range(5)]
 for i,r in enumerate(a):
  for key in r:
   if key.startswith(('cpu_','rebuild_'))or key.endswith(('_ic','_gw')):
    r[key]=round(statistics.median(s[i][key]for s in trials),5)
   else:assert all(s[i][key]==r[key]for s in trials)
 print('aggregates',{k:round(sum(x[k]for x in a),3) for k in a[0]if k.startswith(('cpu_','rebuild_'))or k.endswith(('_ic','_gw'))},a[-1]['links'])
 if not (P/'bench/cpu.csv').exists():
  csvsave('bench/cpu.csv',a);dump('bench/measurements.json',trials)
 else:
  prev=readcsv('bench/cpu.csv')
  assert all(str(a[i][k])==x[k]for i,x in enumerate(prev)for k in x if not(k.startswith(('cpu_','rebuild_'))or k.endswith(('_ic','_gw'))))
if __name__=='__main__':bench()
