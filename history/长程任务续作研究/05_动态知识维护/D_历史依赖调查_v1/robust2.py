"""Original thread-only annotation and independent scope-sensitive recoding using pre-outcome records."""
from standards2 import *
ALT=ROOT/'audit/alternatives'
def compare():
    rows=readcsv(ALT/'单件替代集合.csv');X=db()
    seen=json.loads((B2/'routes.json').read_bytes());sources=json.loads((ROOT/'protocols/02.lock.json').read_bytes())['freeze']['allowed']
    pairs=readcsv(ALT/'互补片段.csv')
    plans={}
    for r in rows:
        k=r['decision'];broad=set(r['single_ids'].split());exact=set(r['strict_ids'].split());main=set(sources[k])
        assert exact<=main<=broad and all(X[y]['ts']<X[k]['ts']for y in broad)
        assert X[max(broad,key=lambda y:X[y]['ts'])]['ts']==X[sources[k][-1]]['ts']
        plans[k]=exact,main,broad
    out=[]
    for m in METHODS:
        c=Counter()
        for k,(e,a,b) in plans.items():
            s=set(seen[k]['methods'][m]['sent'])
            c['tight']+=bool(e&s);c['primary']+=bool(a&s);c['wide']+=bool(s&b) or any(p['decision']==k and {p['id1'],p['id2']}<=s for p in pairs)
            c['outside']+=len((b-a)&s)
        out.append(dict(method=m,**c))
    print(out)
    save_csv(B2/'robust.csv',out)
if __name__=='__main__':compare()
