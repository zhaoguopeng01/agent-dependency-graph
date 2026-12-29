from compare11 import *
from readback11 import build
from collections import Counter
def reconcile():
    pairs={}
    for sheet,id1,id2 in [('mask11','judgment_A','judgment_B'),('mask_extra','extra_A','extra_B')]:
        sel=read(ROOT/(sheet+'.json'))
        a,b=[read(ROOT/(f+'.json')) for f in (id1,id2)]
        require(a.keys()==b.keys()==set().union(*(x['pairs'].keys() for x in sel.values())),'blind coverage')
        for k,doc in sel.items():
            parts=source(k)
            for i,(x,y) in doc['pairs'].items():
                key=k,parts[x-1][0],parts[y-1][0]
                require(i==fp(key)[:9] and key not in pairs,'masked identity')
                require(all(r[i][0] in score11.DEF and r[i][1] for r in (a,b)),'rating')
                pairs[key]=a[i][0] if a[i][0]==b[i][0] else '分歧'
    old=score11._reference()[3]
    overlap=set(old)&pairs.keys()
    def counts(lst):
        return dict(Counter(pairs[x] for x in map(tuple,lst)))
    results={}
    for m,x in read(ROOT/'compare_result.json').items():
        results[m]=[counts(a['lanes']['reviewable']['unjudged']) for a in x['rounds']]
    return dict(n=len(pairs),summary=dict(Counter(pairs.values())),prior=len(overlap),
                unseen=len(pairs)-len(overlap),unseen_labels=dict(Counter(v for k,v in pairs.items() if k not in old)),
                agreement_with_old=sum(pairs[k]==old[k] for k in overlap),per_run=results)
def pins():
    entries=build();require(entries==read(ROOT/'pincheck.json'),'pin drift')
    a,b=read(ROOT/'pin_A.json'),read(ROOT/'pin_B.json')
    require(a.keys()==b.keys()==set().union(*(d['claims'].keys() for d in entries.values())),'claim check')
    joint=Counter()
    for k in a:
        require(all(d[k][1] and d[k][0] in ('所引行充分','同件补足','仍需复核') for d in (a,b)),'claim review')
        joint[a[k][0] if a[k][0]==b[k][0] else '分歧']+=1
    return dict(total=len(a),both=dict(joint))
def measure():return dict(directions=reconcile(),evidence=pins())
if __name__=='__main__':
    res=measure();print(res)
    write(ROOT/'blind_result.json',res)
