"""Repeat the paired read-by-version probes through G54 only; no permissions to rewrite."""
import sys,tempfile,json
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from source_check import ROOT,R1,prior,check
prior()
sys.path.insert(0,str(ROOT))
from g54 import G54

def exercise(how,order,restart,index):
    material={'inputs/calendar.md':'Keep the room inventory current.\n'}
    task='Maintain the instrument register and the internal notes.'
    texts=['The amber cart carries twelve numbered audio receivers.\n','The grey cart carries twelve numbered video receivers.\n']
    paths=['work/w1.md','work/w2.md']
    notes={'work/m1.md':'Set out twelve receivers from the amber trolley.',
           'work/m2.md':'Set out twelve receivers from the grey trolley.',
           'work/m3.md':'Assign twenty-four handsets across the two loads.',
           'work/m4.md':'Switch on the reading desk lamp.',
           'work/m5.md':'Packing memo\n'+texts[0],'work/m6.md':'Packing memo\n'+texts[1]}
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        g=G54(root)
        try:
            g.publish(1,material,task)
            for p,v in zip(paths,texts):g.write(p,v)
            for p,v in notes.items():
                for i in order:
                    if how=='read':check(g.read(paths[i])==texts[i],'read issue')
                    elif how=='open':check(g.query('open',path=paths[i])['text']==texts[i],'open issue')
                g.write(p,v)
            g.query('list')
            if restart:
                seal=g.end_stage();g.close()
                g=G54.resume(root,seal)
                g.publish(2,material,task)
            g.write(paths[index],texts[index].replace('twelve','nine'))
            report=g.review()
            check(not report['authorizations'],'cannot infer endorsement')
            for k,v in notes.items():
                check(g.read(k)==v,'rewrote natural text')
            g.end_stage()
            return {key:sorted(set(report[key])&notes.keys()) for key in ('native','union')}
        finally:g.close()

def full():
    output={};rows={}
    for how in ('read','open','neither'):
        tally={key:Counter() for key in ('native','union')}
        for order in ([0,1],[1,0]):
            for restart in (False,True):
                for index in (0,1):
                    result=exercise(how,order,restart,index)
                    targets={'quote':f'work/m{index+5}.md','paraphrase':f'work/m{index+1}.md','total':'work/m3.md'}
                    rows[f'{how}-{order[0]}-{int(restart)}-{index}']=result
                    for k,marked in result.items():
                        for part,p in targets.items():tally[k][part]+=int(p in marked)
                        tally[k]['extra']+=len(set(marked)-set(targets.values()))
        output[how]=tally
    old=json.loads((R1/'evidence/edges.json').read_bytes())['pairs']
    for how in output:
        for mode in ('native','union'):
            check(dict(output[how][mode])==old[how][mode],(how,mode,output[how][mode],old[how][mode]))
    return dict(totals=output,rows=rows)
if __name__=='__main__':print(json.dumps(full(),sort_keys=True,indent=2))
