"""Measure execution, checkpoint, recovery and separately a single-source query."""
import gc,json,sys,platform
from statistics import median
from cases5 import *
from replay5 import State,clock,lapse,replay,scan,METHODS
from importlib.metadata import version

REPS=5
def summarize(records):
    result={}
    for batch,codes in [('packages',PKG),('meetings',CONF)]:
        common=[sum(r[code]['input'][0] for code in codes) for r in records]
        stats=dict(input_cpu=median(common),input_wall=median(sum(r[c]['input'][1] for c in codes) for r in records))
        for m in METHODS:
            allruns=[]
            for r in records:
                a=[(c,t,cost) for c in codes for t,cost in enumerate(r[c][m])]
                part=lambda j,i:sum(x[j][i] for c,t,x in a)
                run,save,restore=[part(j,0) for j in range(3)]
                inc=sum(r[c]['input'][0] for c in codes)
                w=sum(part(j,1) for j in range(3))
                cold=sum(x[0][0] for c,t,x in a if t==0)
                allruns.append(dict(cold=cold,maintain=run-cold,run=run,save=save,restore=restore,
                    no_restart=run+save,total=run+save+restore,wall=w,
                    input_total=inc+run+save+restore,input_wall=sum(r[c]['input'][1] for c in codes)+w,
                    snapshot_bytes=sum(x[3] for c,t,x in a),last_bytes=sum(r[c][m][-1][3] for c in codes),
                    jobs=sum(x[4] for c,t,x in a)))
            stats[m]={k:median(row[k] for row in allruns) for k in allruns[0]}
        result[batch]=stats
    return result

def query(code,frames):
    g=State('G5');log=State('journal');probes=0
    seq=[]
    for _,raw in frames:
        src=prepare(code,raw,g.data,False)
        if g.data:
            jobs,_=recipe(code,g.data,False)
            for p in sorted(src):
                if g.data[p]==src[p]:continue
                assert set(g.graph.source_changes([p]))==scan(log.links,jobs,[p])
                seq.append((g.graph,log.links.copy(),list(jobs),p))
        g.step(code,raw);log.step(code,raw)
        # Store immutable instances for queries on the previous snapshot.
        g=State.load('G5',g.save())
    assert seq
    times=[];cycles=150
    for i in range(REPS):
        row={}
        for mode in (['G5','journal'] if i%2 else ['journal','G5']):
            st=clock()
            if mode=='G5':
                for _ in range(cycles):
                    for obj,links,order,p in seq:obj.source_changes([p])
            else:
                for _ in range(cycles):
                    for obj,links,order,p in seq:sorted(scan(links,order,[p]))
            row[mode]=lapse(st)[0]*1000/(cycles*len(seq))
        times.append(row)
    return dict(count=len(seq),cycles=cycles,us=times,median={k:median(r[k] for r in times) for k in times[0]})

def measure():
    records=[]
    for j in range(REPS):
        row={}
        for code in (PKG+CONF if not j%2 else (PKG+CONF)[::-1]):
            st=clock();frames=list(inputs(code));r={'input':lapse(st)}
            for m in METHODS[j:]+METHODS[:j]:
                gc.collect()
                r[m]=replay(code,m,measure=True,frozen=frames)
            row[code]=r
        records.append(row)
        print('round',j+1,flush=True)
    q={code:query(code,list(inputs(code))) for code in PKG+CONF}
    return dict(cpu_ms=True,storage='UTF-8 JSON in memory',repeats=REPS,python=sys.version,
        platform=platform.platform(),packaging=version('packaging'),raw=records,
        median=summarize(records),query=q)
if __name__=='__main__':
    v=measure()
    with open('cost.json','x') as f:json.dump(v,f,ensure_ascii=False,indent=1)
    print(json.dumps(v['median']))
    for k,r in v['query'].items():print(k,r['count'],r['median'])
