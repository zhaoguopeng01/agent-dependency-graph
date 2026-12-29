"""Time unmetered local work separately from model tokens."""
from network11 import Network11
from graph10 import Network10
from checklayout11 import fixture,answers
from local11 import *
from statistics import median
from time import process_time_ns
import platform

def measure():
    out={}
    for t in (2,6):
        n,z=fixture(t);pages=answers(t)
        runs={'rc10':[], 'rc11':[]}
        for i in range(8):
            for name in list(runs)[::1 if i%2==0 else -1]:
                e=(Network11 if name=='rc11' else Network10)(n.g,n.d)
                a=process_time_ns()
                s=e.prepare(z,3)
                b=process_time_ns()
                r=e.review_read(s,pages)
                c=process_time_ns()
                assert not r['over'] and not r['unresolved']
                if i:runs[name].append([round((b-a)/1e6,3),round((c-b)/1e6,3),round((c-a)/1e6,3)])
        out[str(t)]={name:dict(raw_ms=xs,median_ms=[median(a) for a in zip(*xs)]) for name,xs in runs.items()}
    return dict(python=platform.python_version(),times=out)
if __name__=='__main__':
    data=measure()
    print({t:{k:v['median_ms'] for k,v in row.items()} for t,row in data['times'].items()})
    write(ROOT/'cpu_result.json',data)
