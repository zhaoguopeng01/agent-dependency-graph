"""A->B->C, outer reviewer approved all steps; consumption order is immaterial.
No running the harness. Compare both orders of the monitored parent set.
"""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from nl_r2_edges import pins,ReadTests,key,GOAL,BASIS,write,spec
def trial(case,seq):
    x=ReadTests();x.setUp()
    x.send();x.write()
    b=x.sign()['key']
    a=key(x.first);bb=key(x.second)
    orig=x.first
    x.t.forget('next')
    x.first=x.second;x.second='接班记录2.md';x.parent=b
    x.send(x.capture(who='third'),who='third')
    x.write('再接手。'+BASIS,who='third')
    x.sign();cc=key(x.second)
    kb=[a,bb,cc]
    def status():return [x.g.draft_state(x.g.x['actions'][k]) for k in kb]
    assert status()==['verified']*3
    assert set(x.t.children)=={a,bb}
    if case=='revoke':x.g.x['actions'][a]['shared']=False
    elif case=='resign':x.g.owner_check(orig,**{**spec(x.g,orig,BASIS,('批准件.md','另证.md')),'reason':'新签同文'})
    elif case=='retire':x.g.retire_artifact(orig)
    elif case=='rewrite':write(x.g,orig,'新规，暂停。','first')
    elif case=='branch':x.g.publish('另证.md',2,None,revoked=True)
    elif case=='all-gone':
        x.g.publish('批准件.md',2,None,revoked=True)
        x.g.publish('另证.md',2,None,revoked=True)
    elif case=='other':x.g.publish('无关.md',1,'晚餐调整。')
    result=dict(event=case,order=seq,after_event=status())
    for phase in ['first','second']:
        z=x.t.impact([kb['ABC'.index(i)]for i in seq])
        result[phase]=dict(targets=['ABC'[kb.index(t['target'])]for t in z],state=status(),
             visible_final=x.g.inspect_draft(x.second)['state'])
    return result
if __name__=='__main__':
    versions=pins()
    z=[trial(case,seq)for case in ['revoke','resign','retire','rewrite','branch','all-gone','other']for seq in ['AB','BA','A']]
    assert pins()==versions
    print(json.dumps(dict(pins=versions,order='A B C',cases=z),ensure_ascii=False,indent=1))
