"""Produce model inputs through G55. No scores, gold tags or old predictions are loaded."""
import sys,json,tempfile,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
LINE=ROOT.parent
SRC=LINE/'G5_3_研究副本_r1'
V4=LINE.parent/'论文实验线/离线接入_v4'
sys.path[:0]=[str(ROOT),str(V4)]
from g55 import G55
from semantic55 import PROMPT,wire,mark,require
from checks.frozen_cases import materials
from contextlib import contextmanager

def dataset():
    for prefix,sub in [('A','independent'),('B','independent_b'),('C','independent_c')]:
        for row in json.loads((SRC/sub/'stream.json').read_bytes()):
            yield prefix+row['case'][-2:],row['sources'],{**row['sources'],**row['changes']},row['reads'],row['drafts'],[
                'Prepare the working records.','Review the new release and check current decisions.']
    for k,r in materials().items():
        yield 'D'+k,r['v1'],r['v2'],sorted(r['v1']),r['work'],r['questions']

@contextmanager
def graph(row):
    case,docs,changes,reads,drafts,tasks=row
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        g=G55(root)
        try:
            g.publish(1,docs,tasks[0])
            for p in reads:require(g.read(p)==docs[p],'wrong source')
            for p,v in drafts.items():g.write(p,v)
            seal=g.end_stage();g.close()
            g=G55.resume(root,seal)
            g.publish(2,changes,tasks[1])
            yield g
        finally:g.close()

def previous_packet(p):
    # Only for comparison with the recorded first-pass input. Preserve the
    # pilot packet separately from the explicit negative confirmation.
    if p.get('coverage'):
        require(p['changes']==[] and not p.get('incomplete'),'unjustified confirmation')
        return {k:v for k,v in p.items() if k not in ('changes','coverage')}
    return p

def build():
    out={}
    for row in dataset():
        with graph(row) as g:
            plan=g.prepare_review('working',since=1)
            require(plan['complete'] and len(plan['packets'])==1 and len(plan['index'])==len(row[4]),'coverage')
            out[row[0]]=previous_packet(plan['packets'][0])
    return dict(prompt=PROMPT,cases=out)
if __name__=='__main__':
    dest=ROOT/'audit'/'inputs.json'
    raw=wire(build())
    if '--initial' in sys.argv:
        with dest.open('xb') as f:f.write(raw)
    require(dest.read_bytes()==raw,'model inputs changed')
    print(len(raw),mark(json.loads(raw)))
