"""Post-audit sensitivity, not a new score. Rotate contents over three fixed paths and write positions.
Always feed the exact same texts and public chronology. Evaluate after collecting all raw responses.
"""
from pathlib import Path
import sys,itertools,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.util import ROOT,require,readjson,writejson,enforce,digest
from checks.frozen_cases import materials,rubric,P,freeze
from checks.influence import run
def project(data,order):
    obs={}
    for key,case in data.items():
        obj=copy.deepcopy(case)
        obj['work']={p:case['work'][P[order[i]]] for i,p in enumerate(P)}
        out=run(obj)
        obs[key]={'inputs':out['inputs'],'state':[out['drafts'][p]['visible'] for p in P],
                  'link_count':[len(out['drafts'][p]['links']) for p in P]}
    return obs
def main():
    enforce()
    require(readjson(ROOT/'records/i5_preflight.json')==freeze(),'locked primary scenarios')
    raw=[{'order':list(o),'observed':project(materials(),o)} for o in itertools.permutations(range(3))]
    baseline=readjson(ROOT/'results/02_g_observations.json')['summary']['cases']
    moves=[];out=[]
    for x in raw:
        tp=other=first_id=first_else=0
        for key,r in x['observed'].items():
            ids=sorted(x['order'][j] for j,z in enumerate(r['state']) if z=='changed')
            if ids!=baseline[key]['prompted']:moves.append([x['order'],key,ids])
            targets=set(rubric()[key][2])
            tp+=len(targets & set(ids));other+=len(set(ids)-targets)
            first_id+=int(x['order'][0] in targets);first_else+=int(x['order'][0] not in targets)
        out.append(dict(order=x['order'],hit=tp,extra=other,needed_in_slot_1=first_id,other_in_slot_1=first_else))
    require(sum(x['needed_in_slot_1'] for x in out)==26,'equal placement')
    result=dict(original_preserved=True,no_new_independent_units=True,misaligned=moves,counts=out,raw=raw)
    print('mismatch',len(moves),'hit,extra by rotation',[(r['hit'],r['extra']) for r in out])
    p=ROOT/'results/12_position_check.json'
    if '--write' in sys.argv:writejson(p,result)
    else:require(readjson(p)==result,'position check')
if __name__=='__main__':main()
