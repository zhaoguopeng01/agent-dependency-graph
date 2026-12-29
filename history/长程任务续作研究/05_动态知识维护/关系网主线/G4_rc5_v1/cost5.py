"""Paired microbenchmark over the fixed seven snapshots. No model calls."""
from fields5 import *
def structural():
    rows=[]
    for k in K:
        v,c,_=load(k)
        g,z=compute(v,c,audit=True)
        edges=sum(len(d) for d in z.n.links.values())
        def nbytes(x):return len(fmt(x).encode())
        rows.append(dict(k=k,n=len(c),review=sum(x['review'] for x in g['rows']),inputs=len(z.inputs),gates=len(z.ops),edges=edges,
                         added=z.counts[1],log_bytes=nbytes(z.n.trace),index_bytes=nbytes(g)))
    return rows
def cpu():
    data=[load(k)[:2] for k in K]
    parsed=[snapshot(v,c) for v,c in data]
    def ready():return [Branches(Network('review','AB'),'current',a,c) for _,_,a,b,c in parsed]
    times=defaultdict(list)
    # Cold costs include text extraction, final candidate projection and any trace writes.
    # Pure propagation: D and G both have the compiled formulas, including parsing already paid.
    for i in range(16):
        store=ready()
        def cold_g():return [compute(v,c)[0] for v,c in data]
        def cold_d():return [compute(v,c,'scan')[0] for v,c in data]
        def extract():return [snapshot(v,c) for v,c in data]
        def warm_g():
            out=[]
            for z,(_,_,_,b,c) in zip(store,parsed):
                z.apply(b);out.append([z.value(y) for y in c if y.startswith('review:')])
            return out
        def warm_d():
            out=[]
            for _,_,a,b,c in parsed:
                vals=scan({**a,**b},c);out.append([vals[y] for y in c if y.startswith('review:')])
            return out
        out={}
        fns=[cold_g,cold_d,extract,warm_g,warm_d,ready]
        for fn in (fns if i%2 else fns[::-1]):
            t=time.process_time_ns()
            out[fn.__name__]=fn()
            ms=(time.process_time_ns()-t)/1e6
            if i:times[fn.__name__].append(ms)
        assert out['cold_g']==out['cold_d'] and out['warm_g']==out['warm_d']
    return dict(median={k:statistics.median(v) for k,v in times.items()},raw=times,rows=structural(),python=sys.version)
if __name__=='__main__':
    q=cpu();put(HERE/'cpu.json',q)
    print(q['median'])
    print({k:sum(r[k] for r in q['rows']) for k in ('n','review','inputs','gates','edges','log_bytes','index_bytes')})
    print([sum(r['added'][i] for r in q['rows']) for i in range(3)])
