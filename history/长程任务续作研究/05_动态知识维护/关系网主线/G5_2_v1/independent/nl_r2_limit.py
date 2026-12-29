"""Same publication pair. A hard qualifier can be in the task only.
No test client or external services. Treat refetch as an acceptable outcome.
"""
from pathlib import Path
import json,sys,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parent))
from nl_r2_edges import pins,ReadTests,key,BASIS,write,spec,R as ROOT
from test_scope import Scope,W,Q,R,P,A,B
from lineage import features
def versions():
    t=pins()
    for f in ('r2/test_scope.py','reach52.py'):t[f]=hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
    return t
def trial(claim,q,case):
    x=Scope();x.start(claim=claim,goal=q)
    new='本周仅可观测三小时。'
    prior=x.x.draft_state(x.r)
    x.x.publish(B,2,new)
    pre=x.x.draft_state(x.r)
    action=x.t.limit_context({key(W):prior},[B])
    post=x.x.draft_state(x.r)
    reply=x.x.inspect_draft(W)
    return dict(case=case,body=claim,goal=q,old=P,new=new,common=sorted((features(P)|features(new)|features(B))&(features(claim)|features(q))),
        before=prior,at_publish=pre,after=post,record=action,output=reply['state'],basis=reply.get('basis'),
        can_authorize=reply.get('can_authorize'),must_recheck=case!='unrelated')
def legacy():
    # Simulate a prior release which lacks this one optional field.
    x=ReadTests();x.setUp();x.send();x.write();x.sign();x.t.forget('next')
    x.row().pop('work_text_hash',None)
    item=x.write('新标题\n正文。'+BASIS,turn='U')[0]
    assert item['locations']==[[7,7+len(BASIS),2]]
    try:x.sign([])
    except ValueError as e:return dict(location=item['locations'],without_parent=str(e))
    raise AssertionError('approved despite missing parent')
if __name__=='__main__':
    v=versions()
    z=[trial(R,Q,'unrelated'),
       trial(R,'仅当本周采集满240分钟，物资台账才按颜色分别编目，未达时改用日期。','task-only-condition'),
       trial('许可时长合计 240 分钟。','核对本周时长。','different-units'),
       trial('该项目已符合放行标准。','本周时长满240分钟才能放行。','no-digit-in-claim'),
       trial('获准从午夜持续到凌晨四点。','审阅本周许可。','time-interval')]
    y=legacy()
    assert versions()==v
    print(json.dumps(dict(pins=v,legacy=y,cases=z),ensure_ascii=False,indent=1))
