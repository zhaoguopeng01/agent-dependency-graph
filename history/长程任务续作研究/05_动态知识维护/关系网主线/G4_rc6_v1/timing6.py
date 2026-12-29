"""Process CPU only, excluding disk, token counting, external calls and inherited state reconstruction."""
from freeze6 import *
def run():
    pool={k:prior(k) for k in TRIALS}
    raw=defaultdict(list)
    for i in range(16):
        sets={a:[(d,deepcopy(n)) for k,(d,n) in pool.items()] for a in ('G6','D','R5')}
        def representation():
            return [frames(d['input'],d['conditions'],d['refs']) for d,n in sets['D']]
        def run5():
            return [fields5.compute(d['input'],act5.decode(d),net=n,space='delivery')[0] for d,n in sets['R5']]
        tasks={'G6':lambda:[infer(d,n) for d,n in sets['G6']],'D':lambda:[infer(d) for d,n in sets['D']],'R5':run5,'extract':representation}
        record={}
        for a in list(tasks)[::1 if i%2 else -1]:
            at=time.process_time_ns();record[a]=tasks[a]();ms=(time.process_time_ns()-at)/1e6
            if i:raw[a].append(ms)
        assert record['D']==record['G6'] and record['extract']==[v['frames'] for v in record['G6']]
        assert [e['rows'] for e in record['R5']]==[v['fields'] for v in record['G6']]
    return dict(python=sys.version,raw=raw,median={a:statistics.median(b) for a,b in raw.items()},
                journals={k:sum(len(fmt(n.trace[len(pool[i][1].trace):]).encode()) for i,(d,n) in zip(TRIALS,sets[k])) for k in ('G6','R5')})
if __name__=='__main__':
    data=run();put(ROOT/'timing.json',data);print(data['median'],data['journals'])
