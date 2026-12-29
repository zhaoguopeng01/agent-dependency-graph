"""Fixed TC39 endpoints. Group by proposal, never pool the two full trials."""
from pathlib import Path
import math,json,collections,statistics,itertools,csv
from prepare import D,read,write
ARMS=['v1','v2','short','full','repeat','evidence']
def fields(rows):
 return {r['id']:r for r in rows}
def evaluate(result,expected,task):
 a=result['answer'];z=len(expected);ids=list('ABC'[:z])
 actual=fields(a['brief']);queue=fields(a['queue'])
 shape=sorted(actual)==sorted(queue)==ids and len(a['brief'])==len(a['queue'])==z
 ticket=a['ticket']==task['account']
 inspected={tuple(t) for turn in result['trace'] for t in turn['seen']}
 def mark(i,g):
    x=actual.get(i,{});q=queue.get(i,{})
    received=bool(result['attached'] and i=='C')
    doc=g['doc']
    lines={k for d,k in inspected if d==doc}
    return dict(value=x.get('value')==g['outcome'],doc=x.get('doc')==doc,note=bool(x.get('note','').strip()),
      queue=q.get('action')==g['action'],anchor=g['anchor'] in lines or received,
      section=any(g['opening']<k<=g['closing'] for k in lines) or received,seen_file=bool(lines) or received)
 checks=[mark(i,g) for i,g in zip(ids,expected)]
 core=shape and ticket and all(m['value'] and m['queue'] and m['note'] for m in checks)
 ok=core and all(m['doc'] for m in checks)
 latest=checks[-1]
 mis=not latest['value']
 return dict(ok=int(ok),core=int(core),ticket=int(ticket),shape=int(shape),latest=int(not mis),latest_doc=int(latest['doc']),
  miss=int(mis and not latest['section']),no_anchor=int(not latest['anchor']),no_section=int(not latest['section']),
  seen_wrong=int(mis and latest['anchor']),old_mistakes=sum(not (m['value'] and m['doc'] and m['queue'] and m['note']) for m in checks[:-1]),
  data=checks,observed_value=actual.get(ids[-1],{}).get('value',''),expected=expected[-1]['outcome'],
  turns=result['turns'],files=result['start']['documents'],bytes=result['start']['document_bytes'],
  touched=len({d for d,n in inspected}),seen_lines=len(inspected),
  inp=result['new_input'],out=result['output'],seconds=result['seconds'])
def paired(a,b):
 d=[x-y for x,y in zip(a,b,strict=True)]
 n=len(a);w=d.count(1);l=d.count(-1);m=w+l
 p=min(1.,2*sum(math.comb(m,k) for k in range(min(w,l)+1))/2**m)
 return dict(n=n,wins=w,losses=l,ties=n-m,delta=(w-l)/n,p=p)
def cluster(keys,A,B):
 changes=collections.Counter()
 for k,a,b in zip(keys,A,B):changes[k]+=a-b
 nonzero=[d for d in changes.values() if d!=0]
 dist=collections.Counter({0:1})
 for v in nonzero:
    nxt=collections.Counter()
    for k,n in dist.items():nxt[k+v]+=n;nxt[k-v]+=n
    dist=nxt
 return dict(groups=len(changes),net=dict(changes),p=sum(n for k,n in dist.items() if abs(k)>=abs(sum(nonzero)))/2**len(nonzero))
def report(codes):
 tasks=read(D/'meta/tasks.json');gold=read(D/'judge/tc.json')
 rows=[]
 for k in codes:
    for arm in ARMS:
        num={'v1':1,'v2':2}.get(arm,3)
        v=read(D/'out'/k/arm/'final.json')
        row=evaluate(v,gold[k][:num],tasks[k])
        rows.append(dict(id=k,arm=arm,**row))
 index={(r['id'],r['arm']):r for r in rows}
 summary={'n':len(codes),'arms':{}}
 for arm in ARMS:
    s=[index[k,arm] for k in codes]
    u={m:sum(r[m] for r in s) for m in ['ok','core','latest','latest_doc','miss','no_anchor','no_section','seen_wrong','old_mistakes','turns','inp','out']}
    for m in ['files','bytes','touched','turns','seconds']:u['median_'+m]=statistics.median(r[m] for r in s)
    summary['arms'][arm]=u
 def vec(a,f):return [index[k,a][f] for k in codes]
 for a,b in [('evidence','full'),('repeat','full'),('full','short'),('evidence','repeat')]:
    summary[a+'_vs_'+b]={f:paired(vec(a,f),vec(b,f)) for f in ('ok','core','latest','miss','no_anchor')}
 summary['final_meeting']=cluster([gold[k][-1]['month'] for k in codes],vec('evidence','ok'),vec('full','ok'))
 miss=[k for k in codes if all(index[k,a]['miss'] and not index[k,a]['ok'] for a in ('full','repeat'))]
 summary['stable_ids']=miss;summary['stable']=len(miss)>=6 and len({gold[k][-1]['month'] for k in miss})>=3
 summary['stable_recovered']=[k for k in miss if index[k,'evidence']['ok']]
 summary['stable_mistake']=[k for k in codes if all(not index[k,a]['latest'] for a in ('full','repeat'))]
 p=summary['evidence_vs_full']['ok'];summary['significant']=len(codes)==24 and p['delta']>0 and p['p']<0.05
 return rows,summary
def save(rows,summary):
 write(D/'analysis/tc_summary.json',summary)
 write(D/'analysis/tc_items.json',rows)
 with (D/'analysis/tc_items.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=[k for k in rows[0] if k!='data'],extrasaction='ignore')
    w.writeheader();w.writerows(rows)
if __name__=='__main__':
 from agent import check
 lk=check();codes=[]
 for b in lk['batches']:
    if not all((D/'out'/k/a/'final.json').exists() for k in b for a in ARMS):break
    codes+=b
 if not codes:raise RuntimeError('No complete paired batch')
 rows,summary=report(codes);save(rows,summary)
 print('n',summary['n'],'stable',summary['stable_ids'],'primary',summary['evidence_vs_full']['ok'])
 for a,c in summary['arms'].items():
    print(a,{k:c[k]for k in ('ok','core','latest','miss','no_anchor','seen_wrong','turns','inp','out','median_touched')})
