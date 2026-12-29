"""Check saved receipts. Exercise only pure functions in workflow52.py on extra candidate passages, no graph or client."""
import ast,hashlib,json,re
from pathlib import Path
R=Path(__file__).resolve().parent.parent
def read(n):return json.loads((R/n).read_bytes())
def sha(n):return hashlib.sha256((R/n).read_bytes()).hexdigest()
def strip(o):
    if isinstance(o,list):return [strip(v) for v in o]
    if isinstance(o,dict):return {k:strip(v) for k,v in o.items() if k!='ticket'}
    return o
n=read('independent/nl_final.json')
a=read('independent/nl_scope_final.json')
assert n['summary']==a['summary'] and strip(n['results'])==strip(a['results'])
assert n['pins']['manifest']==sha('independent/nl_holdout.sha256')
assert n['pins']['gate']==sha('proof/05/final/pins.sha256')
for path,h in n['pins']['implementation'].items():assert sha(path)==h
d=read('proof/05/final/nl_criteria.json')
for path,h in d['sha'].items():assert sha(path)==h
diag=[]
for t in d['diagnostics']:
    p=t['probe']
    assert len(t['needs'])==2 and p['items'][1]['state']=='review'
    assert p['items'][2]['state']=='insufficient' and 'document-type-missing' in p['items'][2]['issues'] and not p['can_authorize']
    diag.append([t['needs'],p['items'][2]['issues']])
histories={}
for path in ['proof/03/qual4_handoff/Dscope.json','proof/03/final1_handoff/Dscope.json']:
    if not(R/path).is_file():continue
    x=read(path)
    assert not x['failures']
    states=[]
    for rev,(call,scope,coverage) in enumerate(zip(x['dynamic'],x['scope_recovery'],x['coverage_checks'],strict=True),1):
        o=call['result'];assert call['ok'] and call['id']==scope['call'] and scope['revision']==coverage['phase']==rev
        assert o['state']=='review' and o['unresolved']==3 and not o['can_authorize']
        r=o['checks'][2];assert r['need']=='南港项目开工许可证'
        assert r['state']==scope['state']==coverage['plan']['items'][2]['state']
        assert r['issues']==scope['issues']==coverage['plan']['items'][2]['issues']
        assert any(call['id'] in q['request']['output_ids'] for q in x['requests'])
        states.append([r['state'],r['issues']])
    assert [v[0] for v in states]==['insufficient','insufficient','review','insufficient']
    histories[path]=states
# Extract only standalone keyword / conjunction functions to avoid imports outside G5_2_v1.
mod=ast.parse((R/'workflow52.py').read_bytes())
allowed={'PROOF','EFFECT','NORMATIVE'}
mod.body=[n for n in mod.body if (isinstance(n,ast.FunctionDef) and n.name in ('obligations','check_document'))
          or (isinstance(n,ast.Assign) and n.targets[0].id in allowed)]
f=dict(re=re,valid=lambda s:type(s)==str and bool(s.strip()))
exec(compile(mod,'workflow52.py','exec'),f)
data=[]
for need,body in [
    ('南港项目开工许可证','南港项目开工许可证已签发，编号甲十一。'),
    ('南港项目开工许可证','南港项目开工许可证\n已签发，编号甲十一。'),
    ('南港项目开工许可证','北港项目开工许可证已签发，编号甲十一。'),
    ('南港项目开工许可证','南港项目开工许可证未获批准。'),
    ('设备校准合格的证明','设备校准合格证明已签发。'),
    ('设备校准合格的证明','设备校准合格证明已签发，持证人须妥善保管。'),
    ('南港项目开工许可证或批复','南港项目开工许可证已签发，编号甲十一。')]:
    r=dict(state='review',evidence=[dict(path='行政公文.md',text=body)])
    data.append([need,body,f['check_document'](need,r)])
pieces=[(v,f['obligations'](v)) for v in ['核对南港项目实测记录和南港项目开工许可证，缺一不可。',
    '核对南港项目开工许可证或批复。','检查研发部设备和工具使用记录。\n- 研发部设备台账']]
print(json.dumps(dict(saved_unchanged=True,sha=d['sha'],diagnostics=diag,handoff=histories,document_signals=data,obligations=pieces),ensure_ascii=False,indent=2))
