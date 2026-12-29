import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import dataset,graph,ROOT,wire,require,previous_packet
from semantic55 import JOINT
from control import plain
def generate():
    cases={}
    prior=json.loads((ROOT/'audit/inputs.json').read_bytes())['cases']
    raw=plain()
    for row in dataset():
        with graph(row) as g:
            plan=g.prepare_review('working',since=1)
            require(plan['complete'] and len(plan['packets'])==1,'incomplete')
            x=plan['packets'][0];cases[row[0]]=x
            require(previous_packet(x)==prior[row[0]],'silent change')
    return {'g':dict(prompt=JOINT,cases=cases),'plain':dict(prompt=JOINT,cases=raw['cases'])}
if __name__=='__main__':
    for name,subjects in generate().items():
        path=ROOT/'audit'/('final_'+name+'.json')
        if '--initial' in sys.argv:
            with path.open('xb') as f:f.write(wire(subjects))
        require(path.read_bytes()==wire(subjects),'batch drift')
        print(name,len(wire(subjects)))
