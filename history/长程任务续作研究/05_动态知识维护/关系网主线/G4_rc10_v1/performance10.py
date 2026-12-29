"""CPU only. Exclude disk I/O, historical reconstruction and evaluation.
Measure material selection separately from fully audited segmentation."""
from graph10 import *
from lifecycle9 import historical,desk,read
from statistics import median
from time import process_time_ns
import json,platform

def benchmark(n=7):
    fixtures=[]
    for t in range(1,7):
        g,d=historical(t);_,z,_=desk(t)
        fixtures.append((t,g,z))
    hot={t:Router() for t,_,_ in fixtures}
    for t,g,z in fixtures:
        assert hot[t].plan(z,g)==screened_plan(z,g)
    def trial(method):
        cpu=[]
        for t,g,z in fixtures:
            start=process_time_ns()
            if method=='rc9':p=screened_plan(z,g)
            elif method=='hot':p=hot[t].plan(z,g)
            elif method=='cold':p=Router().plan(z,g)
            elif method=='split':
                p=Router().plan(z,g)
                if t in (2,6):s=Segments(z,g,p,3)
            cpu.append(process_time_ns()-start)
        return [round(v/1e6,3) for v in cpu]
    methods=['rc9','hot','cold','split']
    runs={m:[] for m in methods}
    for i in range(n):
        for m in methods if not i%2 else methods[::-1]:
            runs[m].append(trial(m))
    return dict(platform=platform.platform(),python=platform.python_version(),runs=runs,
        median_ms={m:round(median(map(sum,v)),2) for m,v in runs.items()},
        two_ms={m:round(median(x[1]+x[5] for x in v),2) for m,v in runs.items()})
if __name__=='__main__':
    b=benchmark()
    print(b['median_ms'],b['two_ms'])
    (ROOT/'cpu_result.json').write_text(json.dumps(b,indent=2))
