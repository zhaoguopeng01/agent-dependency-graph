"""One graph per independent project, source materials and scoring reused unchanged."""
from check51 import bind,save
from g51 import *
from cases5 import PKG,CONF,inputs,prepare,recipe
from vault51 import Vault
from replay5 import clock,lapse,State,encode
from reference5 import expected
from itertools import islice
from collections import Counter

def run(code,frames,mode='delta',measuring=False):
    start=clock()
    assert mode in ['G5','content','journal','delta','audit','portable','full']
    native=mode in ['delta','audit','portable']
    if native:g=G51();store=Vault()
    else:s=State(mode)
    stats=[];results=[]
    for i,(name,raw) in enumerate(frames):
        if i:start=clock()
        if native:
            prior={} if code in PKG or not i else {p:g._typed(p) for p in g._heads if p=='owners' or p.startswith('slots/')}
            src=prepare(code,raw,prior,False)
            jobs,ends=recipe(code,src,False)
            contract=code+'/original-v1:cpython-3.11.8-macos-arm64'
            meta=g.compute_batch(src,jobs,contract,pure=set(jobs))
            ran=[k for k,r in meta['steps'].items() if r['mode']=='computed']
        else:_,ran,ends=s.step(code,raw)
        work=lapse(start)
        st=clock()
        if mode in ('delta','audit'):
            size=store.size();root=store.commit(g);mass=store.size()
            written=mass-size+(64 if size else 0)
        else:
            b=fmt(g.checkpoint()).encode() if native else s.save()
            mass=written=len(b)
        saved=lapse(st)
        st=clock()
        if native:
            g=G51.restore(json.loads(b)) if mode=='portable' else store.restore(root,audit=mode=='audit')
            # Force a full active value cache like the legacy comparator in audit and portable mode.
            if mode in ('audit','portable'):
                for k in g._heads:g._typed(k)
        else:s=State.load(mode,b)
        loaded=lapse(st)
        st=clock()
        if native:answer={p:g.checked_value(p,meta['versions']) for p in ends}
        else:answer={p:s.data[p] for p in ends}
        # Include the same consumer readout in all timing arms.
        stamp=fp(answer)
        fetch=lapse(st)
        stats.append(dict(work=work,save=saved,restore=loaded,readout=fetch,
                          digest=stamp,stored=mass,bytes=written,runs=len(ran)))
        if not measuring:
            if native:
                edges={p:g.state_of(p)['inputs'] for p in jobs}
                if mode!='portable':
                    assert store.restore(root,audit=True).checkpoint()==g.checkpoint()
            else:
                answer={p:s.data[p] for p in ends};edges=s.links.copy()
            results.append(dict(t=i,name=name,answer=answer,ran=ran,edges=edges,
                       modes={k:v['mode'] for k,v in meta['steps'].items()} if native else {}))
    return stats if measuring else results

def assess(code,n=None):
    frames=list(islice(inputs(code),n))
    predictions={m:run(code,frames,m) for m in ('delta','audit','portable','content','journal','G5')}
    truth=expected(code)[:n]
    legacy=json.loads((PARENT/(code+'.json')).read_bytes())['methods']['G5']['timeline']
    tables={}
    for m,rows in predictions.items():
        counts=Counter()
        for i,(row,gold) in enumerate(zip(rows,truth,strict=True)):
            bad={k for k in gold if row['answer'][k]!=gold[k]}
            assert set(row['answer'])==set(gold)
            assert row['edges']==legacy[i]['edges']
            counts['executions']+=len(row['ran'])
            counts.update(row['modes'].values())
            row['bad']=sorted(bad)
            if i:
                due={k for k in gold if gold[k]!=truth[i-1][k]}
                correct=set(gold)-due
                counts.update(periods=1,due=len(due),stable=len(correct),miss=len(bad&due),
                   incorrect_stable=len(correct&bad),extra=len(correct&set(row['ran'])),
                   periods_ok=int(not bad),terminal_calls=len(set(gold)&set(row['ran'])))
            row['answer']={k:fp(v) for k,v in row['answer'].items()}
        tables[m]=dict(counts=counts,results=rows)
    return tables

def report():
    rows={k:assess(k) for k in PKG+CONF}
    summary={m:sum((Counter(a[m]['counts']) for a in rows.values()),Counter()) for m in rows['P3']}
    return dict(summary=summary,rows=rows)
if __name__=='__main__':
    doc=report()
    print(doc['summary']);save('cohort.json',doc)
