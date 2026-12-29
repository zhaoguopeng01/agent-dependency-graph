"""Fresh repeat after fixes, using all known lost items, ambiguity and authoring regression."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import *
from semantic55 import AXIS
from authorship import run
from score import AUDIT,labels
from final_score import score
def load(name):return json.loads((AUDIT/name).read_bytes())
def build():
    pieces=load('frozen_check.json')
    check=load('frozen_first.json')
    require(pieces['prompt']==PROMPT and set(check)==set(pieces['cases']),'first')
    result={}
    for k,p in pieces['cases'].items():
        ids=[r['id'] for r in check[k]]
        require(sorted(ids)==sorted([r['id'] for r in p['items']]),k)
        kept=[r['id'] for r in check[k] if r['status'] in ('keep','replace')]
        if kept:result[k]=dict(p,items=[i for i in p['items'] if i['id'] in kept])
    return dict(prompt=AXIS,cases=result)
def verify():
    primary=load('frozen_check.json')['cases']
    follow=build();require(follow==load('frozen_second.json'),'drift')
    first=load('frozen_first.json');basis=load('frozen_reply.json')
    require(set(basis)==set(follow['cases']),'missing batch')
    packets=run()[0]['packets']
    for key,p in packets.items():require(primary[key]==p,'writer packet')
    results={};details={}
    for row in dataset():
        name=row[0]
        if name not in primary:continue
        with graph(row) as g:
            def model(role,p):
                if role==PROMPT:
                    require(primary[name]==p,'first '+name)
                    return first[name]
                require(role==AXIS and follow['cases'][name]==p,'follow '+name)
                return basis[name]
            outcome=g.assess('working',model,since=1)
            details[name]=outcome
            results[name]={r['path']:r for r in outcome['items'].values()}
            g.end_stage()
    require(set(results)|set(packets)==set(primary),'incomplete')
    _,answers=run(None,review_pair=(first,basis))
    return dict(scored=score(results),details=details,author=answers['judgments'])
if __name__=='__main__':
    if '--initial' in sys.argv:
        with (AUDIT/'frozen_second.json').open('xb') as f:f.write(wire(build()))
    else:print(json.dumps(verify(),ensure_ascii=False,indent=1,sort_keys=True))
