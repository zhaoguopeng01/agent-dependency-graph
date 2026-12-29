"""Independent, non-client regression on witnessed passages. No writes to source graphs."""
from pathlib import Path
import sys,json,hashlib
R=Path(__file__).resolve().parents[1];sys.path[:0]=[str(R/'r2'),str(R)]
from test_lineage import ReadTests,GOAL,BASIS,spec,key,write
def pins():return {file:hashlib.sha256((R/file).read_bytes()).hexdigest() for file in ('r2/lineage.py','r2/runtime52.py','r2/test_lineage.py','g52.py','journal52.py')}
def start():
    x=ReadTests();x.setUp()
    x.send();x.write();x.sign();x.t.forget('next')
    assert x.g.draft_state(x.row())=='verified'
    return x
def change(text):
    x=start()
    rows=x.write(text,turn='U')
    state=x.g.draft_state(x.row())
    output=dict(text=text,expected_locations=[[idx,idx+len(BASIS),text.count('\n',0,idx)+1] for idx in range(len(text)) if text.startswith(BASIS,idx)],links=rows,state=state,children=sorted(x.t.children[key(x.first)]))
    try:
        # Intentionally omit the old parent to test the guard. This is an external
        # sign-off, NEVER a model decision or auto-authorization.
        x.sign([])
        output['owner_without_parent']=x.g.draft_state(x.row())
    except ValueError as ex:output['owner_without_parent']='rejected: '+str(ex)
    return output
def parent(case):
    x=start();k=key(x.first)
    if case=='changed':write(x.g,x.first,'新规，暂停。','first')
    if case=='retired':x.g.retire_artifact(x.first)
    if case=='revoke':x.g.x['actions'][k]['shared']=False
    if case=='one-branch':x.g.publish('批准件.md',2,None,revoked=True)
    if case=='both-branches':
        x.g.publish('批准件.md',2,None,revoked=True)
        x.g.publish('另证.md',2,None,revoked=True)
    if case=='new-sign':
        x.g.owner_check(x.first,**{**spec(x.g,x.first,BASIS,('批准件.md','另证.md')),'reason':'新签同文'})
    if case=='other':x.g.publish('无关.md',1,'晚餐调整。')
    updates=x.t.impact([k])
    return dict(updates=updates,state=x.g.draft_state(x.row()))
if __name__=='__main__':
    info=pins()
    changes={case:change(text) for case,text in dict(prefixed='文档标题\n接手。'+BASIS,sameoffset='接\n。'+BASIS,duplicate='接手。'+BASIS+'摘引。'+BASIS,append='接手。'+BASIS+'附注。',removed='不再讨论时间。',paraphrased='本周仅可观测4小时。').items()}
    tests={case:parent(case) for case in ['changed','retired','revoke','one-branch','both-branches','new-sign','other']}
    assert pins()==info
    print(json.dumps(dict(pins=info,changes=changes,parents=tests),ensure_ascii=False,indent=1))
