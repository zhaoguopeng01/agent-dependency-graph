"""Replay light routes on the old archive, then compare all routes to eligible evidence. No model."""
from simple3 import *
from continue3 import B3,sealed
from standards2 import B1,B2,readcsv,cases,save_csv
from statistics import median
def analyze(allrows,cfg,X,folder,labels):
    out=[];by=defaultdict(list)
    for k,z in allrows.items():
        m=cfg[k];r=m['core'];d=X[k];q=labels.get(k,[])
        assert (r in ('previous','earlier','cross'))==bool(q)
        for a,b in z['methods'].items():
            y=b['sent'];assert len(set(y))==len(y)
            assert all(X[x]['ts']<d['ts']and X[x]['project']==d['project']for x in y)
            assert b['tokens']==packsize(d,[X[i]for i in y])<=PACK
            critical=[v for v in q if set(v)<=set(y)]
            exact=m.get('tight',q)
            assert all(any(set(a)<=set(f) for a in q) for f in exact)
            row=dict(project=d['project'],decision=k,core=r,method=a,above=bool(m['batch']),sent=len(y),
                tokens=b['tokens'],extra=b['tokens']-z['methods']['C']['tokens'],opener=int(m['start']in y),
                header=int(bool(z['methods']['Header']['order'])),prior=' '.join(y),
                hit=int(bool(critical))if q else '',tight=int(any(set(u)<=set(y)for u in exact))if q else '')
            out.append(row)
            if r in ('current','previous','earlier','cross'):by[a].append(row)
    results=[]
    for a in list(METHODS)+list(EXTRA):
        rows=by[a];subset=[x for x in rows if x['hit']!='']
        results.append(dict(method=a,count=len(rows),needed=len(subset),hit=sum(x['hit']for x in subset),tight=sum(x['tight']for x in subset),
           launch=sum(x['opener']for x in rows),docs=sum(x['sent']for x in rows),extra=sum(x['extra']for x in rows),
           on_current=sum(x['extra']for x in rows if x['core']=='current'),total=sum(x['tokens']for x in rows),
           median=median(x['tokens']for x in rows),miss=' '.join(x['decision']for x in subset if not x['hit'])))
        print(*(results[-1][f]for f in ('method','needed','hit','tight','docs','extra','miss')))
    save_csv(folder/'routes.csv',out);save_csv(folder/'retrieval.csv',results)
def build():
    sealed()
    full=g.read(B2/'routes.json')
    labels={k:[[u]for u in ids]for k,ids in g.read(ROOT/'protocols/02.lock.json')['freeze']['allowed'].items()}
    cfg=cases();X=db();archive={}
    for item in readcsv(ROOT/'audit/alternatives/单件替代集合.csv'):
        cfg[item['decision']]['tight']=[[x]for x in item['strict_ids'].split()]
    for k,z in full.items():
        b=add_routes(X[k],X,z['methods'])
        z['methods'].update(b)
        archive[k]=b
        assert b['Pair']['sent'][0]==cfg[k]['start'],k
        cfg[k]['oracle']=[cfg[k]['required']]if cfg[k]['required']else []
    folder=B3/'a';record(folder/'added.json',archive);record(folder/'tasks.json',cfg);record(folder/'support.json',labels)
    analyze(full,cfg,X,folder,labels)
if __name__=='__main__':build()
