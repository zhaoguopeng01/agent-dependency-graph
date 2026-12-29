"""Offline only. Inspect top-level literal inputs; never execute transfer.py or a service."""
from pathlib import Path
import sys,ast,json,hashlib,re
HERE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(HERE))
from g52 import G52,fp
from workflow52 import obligations,review_plan,landmarks
def sha(rel):return hashlib.sha256((HERE/rel).read_bytes()).hexdigest()
M=ast.parse((HERE/'lab/transfer.py').read_bytes())
s=next(f for f in M.body if isinstance(f,ast.FunctionDef) and f.name=='science')
values={n.targets[0].id:ast.literal_eval(n.value) for n in s.body if isinstance(n,ast.Assign)}
com=next(n for n in s.body if isinstance(n,ast.With))
compose=next(n for n in com.body if isinstance(n,ast.FunctionDef) and n.name=='compose')
words=next(n.value for n in ast.walk(compose) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('printf'))
text='\n'.join(re.findall(r"'([^']*)'",words)[1:])+'\n'
def setup():
    g=G52(scope='case')
    for name,body in values['files'].items():g.publish(name,1,body)
    return g
def plan(g,q):
    needs=obligations(q);x=review_plan(g,q)
    assert not x['can_authorize'] and not g._ephemeral
    return dict(goal=q,needs=needs,probe=x,
                preview=[dict(need=which,state=row['state'],candidates=[p['path'] for p in row['positions']]) for which,row in zip([q,*needs],x['items'])])
def measure():
    g=setup();mission=values['mission'];name=values['name']
    main=plan(g,mission)
    roles={k:landmarks(b) for k,b in {**values['files'],name:text}.items()}
    expect={'方案.md':{'plan':1},'实验配置.md':{'configuration':1},'实验记录.md':{'result':1},name:{'conclusion':1,'decision':2,'review':2}}
    assert all(roles[k][r]['first']==j for k,rs in expect.items() for r,j in rs.items()),roles
    source_records=[g.locate(k) for k in values['files']]
    g.remember_read('u',source_records)
    edit=g.record_draft(name,text,who='u',question=mission,purpose='current task')
    row=g.x['actions'][edit['receipt']['node']]
    pre=g.draft_state(row)
    assert not edit['receipt']['certified'] and row['roles']==roles[name]
    assert all(g.x['sources'][k]['roles']==roles[k] for k in values['files'])
    g.publish('第二次更正.md',1,values['revision'])
    post=g.draft_state(row)
    later=plan(g,mission)
    recheck=g.inspect_draft(name)
    assert post=='changed' and recheck['state']!='verified' and any('原结论不再适用' in e['text'] for e in recheck['evidence'])
    assert main['probe']['items'][2]['state']=='insufficient' and later['probe']['items'][2]['state']=='insufficient'
    tests=[]
    for q in [mission.replace('石榴花海棠许可','甲型探测发文许可证'),
              '检查甲型探测实测记录和甲型探测发文许可证，缺一不可。',
              '发文前须逐项核对。\n- 甲型探测实测记录\n- 提供设备校准合格的证明']:
        n=setup()
        tests.append(plan(n,q))
    return dict(sha={f:sha(f) for f in ['workflow52.py','g52.py','journal52.py','reach52.py','lab/transfer.py']},
       inputs=values,output=text,roles=roles,main=main,later=later,pre=pre,post=post,revision_result=recheck,diagnostics=tests)
if __name__=='__main__':print(json.dumps(measure(),ensure_ascii=False,indent=2))
