"""Read only completed T4 files plus immutable dispatch data. No calls to the running host or model."""
import runpy,json,sys,tempfile,subprocess,hashlib
from pathlib import Path as P
sup=P(__file__).resolve().parent
q=runpy.run_path(str(sup/'03_trace.py'))
live=q['live'];load=q['load'];digest=q['digest'];h=q['h']
d=live/'G/4'
docs,dates,new,task=q['contents'](4)
for group in ['R','G']:
    root=live/group
    scene=load(root/'4/scope.json')
    assert scene['files']=={p:digest(s) for p,s in docs.items()}
    assert scene['new']==new and scene['task']==task
    assert scene['old']==[h(root/f'{n}/record.md') for n in range(1,4)]
for row in load(sup/'04_B1.json')+load(sup/'05_T3.json'):
    for k,v in row['files'].items():assert h(q['base']/k)==v
r=q['check'](4,'R')
act=q['packet'](d/'action')
plan=load(d/'plan.json')
a=load(d/'action/input.json')['packet']
assert plan['complete'] and not plan['gaps'] and not plan['undelivered'] and not plan['omitted']
assert plan['stage']==4 and plan['since']==3 and plan['packets']==[a]
assert {v['path']:v['text'] for v in a['evidence'].values() if v['kind']=='current'}==docs
prior=(d.parent/'3/record.md').read_text()
assert ''.join(i['text'] for i in a['items'])==prior
raw=[list(map(str.strip,l.split('|'))) for l in (d/'action/answer.tsv').read_text().strip().splitlines()]
assert len(raw)==len({z[0] for z in raw})==len(a['items'])
keep={z[0] for z in raw if z[1] in ('keep','replace')}
b=load(d/'basis/input.json')['packet']
assert b==dict(a,items=[v for v in a['items'] if v['id'] in keep])
captured=(d/'basis/reads.jsonl').read_bytes()
rows=[json.loads(x) for x in captured.splitlines()]
with tempfile.TemporaryDirectory(dir=sup) as td:
    (P(td)/'input.json').write_bytes((d/'basis/input.json').read_bytes())
    for x in rows:
        resp=subprocess.check_output([sys.executable,'-I','-B','-S',str(q['base']/'control/reader.py'),*x['cmd']],cwd=td)
        assert resp==x['result'].encode()
result=dict(R4=r,G4=dict(action=act,items=len(raw),retained=len(keep),basis_input=h(d/'basis/input.json'),basis_queries=len(rows),basis_read_pin=hashlib.sha256(captured).hexdigest(),basis_has_receipt=(d/'basis/receipt.json').exists()),scopes=dict(sources=len(docs),new=len(new)))
print(json.dumps(result,ensure_ascii=False,indent=2))
