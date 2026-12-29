"""Raw two-snapshot control. Only use supplied source material, never judgments."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from packets import dataset,wire,PROMPT,ROOT,require
def plain():
    out={}
    for name,old,new,_,work,tasks in dataset():
        docs={}
        for stage,batch in [(1,old),(2,new)]:
            for p,t in sorted(batch.items()):
                docs['e'+str(len(docs)+1)]={'stage':stage,'kind':'current' if stage==2 else 'history','path':p,'text':t}
        out[name]=dict(id='b1',task=tasks[1],purpose='working',stage=2,since=1,evidence=docs,
                       items=[dict(id='d'+str(j),path=p,text=t) for j,(p,t) in enumerate(sorted(work.items()),1)])
    return dict(prompt=PROMPT,cases=out)
if __name__=='__main__':
    file=ROOT/'audit/plain.json'
    payload=wire(plain())
    if '--initial' in sys.argv:
        with file.open('xb') as f:f.write(payload)
    require(file.read_bytes()==payload,'baseline drift')
    print(len(payload))
