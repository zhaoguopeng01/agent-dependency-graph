from assess11 import *
from network11 import candidate_receipt,merge
import focused11

def extend():
    methods,costs=collect()
    threads={one(m,k,j)['usage']['thread'] for m in methods for k in DOCS for j in (1,2,3)}
    runs=[];bills=[]
    for j in (1,2,3):
        doc={};bill=Counter()
        for k in DOCS:
            a=focused11.one(k,j)
            u=a['usage']
            require(not a['invalid'] and u['thread'] not in threads and u['events']==1 and u['stop']=='stop','filter')
            threads.add(u['thread'])
            bill.update({f:u[f] for f in ('input','output','reason','cached')})
            doc[k]=a['edges']
        runs.append(doc);bills.append(dict(bill,total=bill['input']+bill['output']))
    require(len(threads)==27,'independence')
    methods['focus']=runs;costs['focus']=bills
    fused=[]
    for j in range(3):
        q={}
        for k in DOCS:
            # Reproduce the original direction vote. Requiring agreement on
            # the semantic type is evaluated separately in typed11.
            q[k]=vote([r[j][k] for r in methods.values()],2)
        fused.append(q)
    methods['panel']=fused
    costs['panel']=[dict(total=sum(x[j]['total'] for x in costs.values())) for j in range(3)]
    return methods,costs
def additional():
    known=union_blind()
    methods,_=extend()
    out={}
    for k in DOCS:
        parts=source(k);loc={x[0]:j+1 for j,x in enumerate(parts)}
        old=read(ROOT.parent/'G4_rc6_v1/pair_check/blind.json')[k]['candidates']
        used={fp([k,*direction(p)])[:9] for p in old}|set(known[k]['pairs'])
        candidates={fp([k,*direction(p)])[:9]:[loc[p['src']],loc[p['dst']]] for doc in methods['focus'] for p in doc[k]}
        fresh={a:b for a,b in candidates.items() if a not in used}
        if fresh:out[k]=dict(text=known[k]['text'],pairs=dict(sorted(fresh.items())))
    return out
def report2():
    methods,costs=extend()
    out={}
    for m,runs in methods.items():
        measure=score11.stability(runs)
        out[m]=dict(cost=costs[m],total=sum(c['total'] for c in costs[m]),
            stability=measure,rounds=[score11.score(p) for p in runs])
    return out
if __name__=='__main__':
    obj=additional()
    print({k:len(x['pairs']) for k,x in obj.items()})
    write(ROOT/'mask_extra.json',obj)
    for m,v in (res:=report2()).items():
        print(m,v['total'])
        for lane in ('semantic','reviewable'):
            s=v['stability']['lanes'][lane]
            print(lane,s['confirmed_each'],s['confirmed_all'],s['mean_pairwise'],s['sizes'],[r['lanes'][lane]['checked']['不成立'] for r in v['rounds']])
        print('event',v['stability']['events']['confirmed_each'])
    write(ROOT/'compare_result.json',res)
