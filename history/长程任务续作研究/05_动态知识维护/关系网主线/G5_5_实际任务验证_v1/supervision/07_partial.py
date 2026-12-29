"""Verify read-only handover while G T6 is pending. Rebuild publication and in-scope materials from the immutable archive."""
from pathlib import Path as P
import json,runpy
sup=P(__file__).resolve().parent
lib=runpy.run_path(str(sup/'03_trace.py'));j=lib['load']
root=lib['live']/'G';base=lib['base']
d=root/'5/action'
meta=j(d/'input.json')['packet']['evidence']
orders=[json.loads(s)['cmd'] for s in (d/'reads.jsonl').read_text().splitlines()]
old=[k for q in orders[9:15] for k in q[1:]]
new=[k for q in orders[15:21] for k in q[1:]]
assert len(old)==len(new)==46
for k,v in zip(old,new,strict=True):
    a,b=meta[k],meta[v]
    assert a['path']==b['path'] and a['text']==b['text'] and a['kind']=='history' and b['kind']=='current'
result={}
for t,idx in [(5,24),(6,43)]:
    path=root/str(t)
    docs,dates,newids,task=lib['contents'](t)
    plan=j(path/'plan.json'); alerts=j(path/'alerts.json')
    assert plan['complete'] and not plan['gaps']
    assert 'work/record.md' in alerts['invalid'] and 'work/record.md' in alerts['native']
    packet=plan['packets'][0]
    assert packet==j(path/'action/input.json')['packet']
    assert {r['path']:r['text'] for r in packet['evidence'].values() if r['kind']=='current'}==docs
    row=packet['items'][idx-1]
    assert row['text']==(root/'4/record.md').read_text().splitlines(keepends=True)[23]
    assert all(r['same_text_now'] for r in row['declared'])
    basis=j(path/'basis/input.json')['packet']
    assert row in basis['items']
    assert row['id']==f'd{idx}'
    act=(path/'action/answer.tsv').read_text().splitlines()[idx-1]
    assert act.startswith(f'd{idx}|keep|')
    result[t]=dict(invalid=alerts['invalid'],native=alerts['native'],count=len(plan['index']),record=row,reply=act,basis_visible=True)
    if t==5:
        assert j(path/'advice.json')['items']['d24']['status']=='keep'
        assert j(path/'inspect.json')['errors']==j(root/'4/inspect.json')['errors']
        result[t]['basis']=j(path/'advice.json')['items']['d24']['basis']
for name in ['04_B1.json','06_B2.json','07_T5.json']:
    for x in j(sup/name):
        for p,v in x['files'].items(): assert lib['h'](base/p)==v,p
result['R6']=lib['check'](6,'R')
result['A6']=lib['packet'](root/'6/action')
result['identical_doc_pairs']=[(a,b,meta[a]['path']) for a,b in zip(old,new,strict=True)]
print(json.dumps(result,ensure_ascii=False,indent=1))
