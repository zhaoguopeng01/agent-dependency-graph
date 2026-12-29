"""Controlled read omission. No claim of autonomous file choice."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay import development,ordinary,score,dev_gold,write,HERE,require
def run(n):
    results={}
    for data in development(n):
        data['reads']=[]
        results[data['case']]=ordinary(data)
    report=score(results,dev_gold())
    original=json.loads((HERE/f'evidence/dev{n}.json').read_bytes())['results']
    for f in ['first','native','union']:
        print(n,f,report[f]['hit'],report[f]['other'],'changed',sum(results[k][f]!=v[f] for k,v in original.items()))
    dest=HERE/f'evidence/no_reads_{n}.json'
    if not dest.exists():write(dest,dict(summary=report,results=results))
    else:
        old=json.loads(dest.read_bytes())
        require(all(old['summary'][f]==report[f] for f in ['first','native','union']),'replay drift')
if __name__=='__main__':
    for n in [0,124]:run(n)
