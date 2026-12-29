import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import *
from checks.influence import extra
from compact55 import pack,expand,compact_reviewer
from semantic55 import JOINT

def batches():
    for row in dataset():
        if row[0][0]!='D':continue
        name,old,new,reads,work,tasks=row
        more=extra(124)
        yield name,{**old,**more},{**new,**more},reads,work,tasks
def run():
    result={};costs={}
    for row in batches():
        tag=row[0]
        with graph(row) as g:
            plan=g.prepare_review('working',since=1)
            require(plan['complete'] and len(plan['packets'])==1,'capacity')
            src=plan['packets'][0]
            small=pack(src)
            require(expand(small)==src,'lossy')
            require('tables' in small and len(small['evidence'])+sum(len(x['rows']) for x in small['tables'])==len(src['evidence']),'missing')
            require(len(small['items'])==3 and len(src['evidence'])>=128,'missing material')
            result[tag]=small
            costs[tag]=dict(orig=len(wire(src)),compressed=len(wire(small)),sources=len(src['evidence']),
                            native=g.review()['union'],scanned=len(plan['index']))
    return dict(prompt=JOINT,cases=result),costs
if __name__=='__main__':
    doc=ROOT/'audit/expanded.json';full,count=run()
    if '--initial' in sys.argv:
        with doc.open('xb') as f:f.write(wire(full))
    require(doc.read_bytes()==wire(full),'expanded drift')
    print(json.dumps(count,indent=1,sort_keys=True))
