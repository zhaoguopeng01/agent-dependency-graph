"""Post-hoc offline serialisation check on the same four inputs. No writing or model."""
from revise7 import *
from itertools import groupby
def pack(k,q):
    d,_=prior(k);raw=evidence(d['input']);p=deepcopy(q['jobs'][str(k)]['G']['packet'])
    z=q['positions'][str(k)]['plan']
    for key in list(p):
        if key.startswith('待核线索'):del p[key]
    before=deepcopy(p)
    for x in p.get('工作用语原件定位',[]):
        for key,row in list(x.items()):
            if isinstance(row,list) and len(row)==3 and row[0] in raw and raw[row[0]]=='\n'.join(row[1:]):
                x[key]=[row[0],'全文']
    restore=deepcopy(p)
    for x in restore.get('工作用语原件定位',[]):
        for key,row in list(x.items()):
            if isinstance(row,list) and row[1:]==['全文']:x[key]=[row[0]]+raw[row[0]].split('\n',1)
    assert same(restore,before)
    idx={k:v['span'][0] for k,v in z['nodes'].items()}
    groups=defaultdict(lambda:defaultdict(list))
    expected=[]
    for e in z['arcs']:
        if e['state']=='复核':
            a,b=idx[e['src']],idx[e['dst']]
            names='/'.join(e['used'])
            groups[names][a].append(b);expected.append((a,b,names))
    hdr='待核线索（旧稿起点→使用处起点，不证明事实）'
    p[hdr]={g:' '.join(str(a)+'→'+','.join(map(str,sorted(v))) for a,v in sorted(xs.items())) for g,xs in groups.items()}
    recovered=[]
    for g,val in p[hdr].items():
        for row in val.split():
            a,bs=row.split('→')
            for b in bs.split(','):recovered.append((int(a),int(b),g))
    assert sorted(expected)==sorted(recovered)
    n=count(p);size=count(dict(本次材料=d['input'],核对附注=p))
    return dict(packet=p,tokens=n,package=size,roundtrip=len(recovered),fit=n<=620 and size<=16384)
def compute():
    q=read(PIN)
    return {str(k):pack(k,q) for k in REAL}
if __name__=='__main__':
    data=compute()
    for k,v in data.items():print(k,v['tokens'],v['roundtrip'],v['fit'])
