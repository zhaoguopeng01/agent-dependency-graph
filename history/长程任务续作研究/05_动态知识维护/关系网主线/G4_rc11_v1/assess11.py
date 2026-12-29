"""Offline postprocessing; all labels are opened outside the predictor."""
from subject11 import *
import score11
from structure11 import suggest
from collections import Counter,defaultdict

def direction(x):return x['src'],x['dst']
def vote(lists,threshold):
    groups=defaultdict(list)
    for l in lists:
        require(len({direction(e) for e in l})==len(l),'repeat')
        for e in l:groups[direction(e)].append(e)
    return [sorted(v,key=lambda e:(-sum(o['kind']==e['kind'] for o in v),e['kind'],e['basis']))[0] for _,v in sorted(groups.items()) if len(v)>=threshold]
def collect():
    methods={};costs={};threads=set()
    for method in ('old','new'):
        rows=[];cost=[]
        for j in (1,2,3):
            data={};bill=Counter()
            for k in DOCS:
                a=one(method,k,j)
                require(not a['invalid'] and a['edges'],'bad extraction')
                u=a['usage']
                require(u['thread'] not in threads and u['events']==1 and u['stop']=='stop','not independent')
                threads.add(u['thread'])
                bill.update({f:u[f] for f in ('input','output','reason','cached')})
                data[k]=a['edges']
            rows.append(data)
            cost.append(dict(bill,total=bill['input']+bill['output']))
        methods[method]=rows;costs[method]=cost
    return methods,costs
def union_blind():
    methods,_=collect()
    requests={}
    for k in DOCS:
        parts=source(k)
        pairs=set()
        for method,rounds in methods.items():
            for p in rounds:pairs.update(direction(e) for e in p[k])
        pairs.update(direction(x) for x in suggest(parts))
        old=read(ROOT.parent/'G4_rc6_v1/pair_check/blind.json')[k]['candidates']
        previous={direction(x) for x in old}
        # Embed deterministic overlap checks so judges see a mixed set.
        shared=sorted(previous,key=lambda p:fp(['mix',p]))[:max(3,len(previous)//5)]
        sample=(pairs-previous)|set(shared)
        names={x[0]:i+1 for i,x in enumerate(parts)}
        requests[k]=dict(text={str(names[x[0]]):x[1] for x in parts},
            pairs={fp([k,a,b])[:9]:[names[a],names[b]] for a,b in sorted(sample,key=lambda x:fp([k,*x]))})
    return requests
def report():
    methods,cost=collect()
    obj={}
    for m,rows in methods.items():
        vote2={k:vote([row[k] for row in rows],2) for k in DOCS}
        obj[m]=dict(cost=cost[m],total=sum(c['total'] for c in cost[m]),rounds=[score11.score(p) for p in rows],
            stability=score11.stability(rows),majority=score11.score(vote2))
    obj['structure']=score11.score({k:suggest(source(k)) for k in DOCS})
    return obj
if __name__=='__main__':
    a=report()
    for m in ('old','new'):
        print(m,a[m]['total'])
        for name in ('semantic','reviewable'):
            e=a[m]['stability']['lanes'][name]
            print(name,e['confirmed_each'],e['confirmed_all'],e['mean_pairwise'],e['sizes'],a[m]['majority']['lanes'][name]['confirmed_ref'])
            print([r['lanes'][name]['checked'] for r in a[m]['rounds']])
        print('event',a[m]['stability']['events']['confirmed_each'])
    write(ROOT/'sol_result.json',a)
    b=union_blind()
    write(ROOT/'mask11.json',b)
    print([len(v['pairs']) for v in b.values()])
