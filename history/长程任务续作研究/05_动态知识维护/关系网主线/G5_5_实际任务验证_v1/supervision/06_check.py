"""Check T4 partial evidence, raw labels, and the legacy location parser without altering the original trajectory."""
import runpy,json,hashlib
from pathlib import Path as P
sup=P(__file__).resolve().parent
base=sup.parent
def load(p):return json.loads(p.read_bytes())
def h(s):return hashlib.sha256(s.encode()).hexdigest()
partial=load(sup/'05_partial.json');full=load(sup/'06_B2.json')
assert full[:2]==load(sup/'05_T3.json') and partial['R4']==full[2]
final=full[3]['readers'][0]
assert all(final[k]==v for k,v in partial['G4']['action'].items())
assert final.keys()-partial['G4']['action'].keys()=={'input_file_bytes','out_bytes'}
assert partial['G4']['basis_input']==full[3]['readers'][1]['receipt']['input']
assert partial['G4']['basis_read_pin']==full[3]['readers'][1]['receipt']['views']
assert partial['G4']['basis_queries']==full[3]['readers'][1]['reads']
result=dict(partial_agrees=True)
for n in [3,4]:
    log=base/'logs'
    labels=load(log/f'labels{n}.json')['main']
    assert labels in (log/f'truth{n}.md').read_text()
    delta=load(log/f'delta{n}.json')
    items=load(base/f'run/live/G/{n}/advice.json')['items']
    assert len(delta)==len(labels)==len(items)
    cnt={'action':0,'detail':0,'need_change':0,'detected':0}
    for i,k in enumerate(labels):
        v=items[f'd{i+1}'];decision=v['status']
        actual=v['basis']['mode'] if decision=='keep' else decision
        expected={'S':'stable','C':'change','F':'refreshed','P':'replace','R':'rule','U':'uncertain'}[k]
        assert delta[i]['reference']==expected and delta[i]['actual']==actual
        same_action=('keep' if k in 'SFR' else expected)==decision
        assert same_action==delta[i]['decision'] and (actual==expected)==delta[i]['same']
        cnt['action']+=same_action;cnt['detail']+=actual==expected
        cnt['need_change']+=k=='C';cnt['detected']+=k=='C' and actual==expected
    result[str(n)]=dict(total=len(labels),**cnt)
d=base/'run/live/G/4'
imp=runpy.run_path(str(base.parent/'G5_3_研究副本_r1/impact.py'))
text=(d/'record.md').read_text()
line=text.splitlines()[23]
sources=load(d/'write/input.json')['packet']['files']
refs,errors=imp['citations'](text,sources)
assert refs==[] and errors==['unknown or ambiguous: 2.4米自12']
match=imp['REF'].findall(line)
assert match==[('2.4米自12','37','')]
assert imp['citations'](line.replace('米自12','米自 12'),sources)==([],[])
inspection=load(d/'inspect.json')
assert inspection['errors']==errors and inspection['refs']==refs
assert len(inspection['uses'])==len(text.splitlines())==72
u=inspection['uses'][23]
assert u['first']==u['last']==24 and u['claim_sha']==h(text.splitlines(keepends=True)[23])
anchors=[]
for o in u['origins']:
    assert o['declared'] and o['read'] and not o['confirmed'] and o['stage']==4
    s=sources[o['path']]
    assert h(s)==o['head'] and h(''.join(s.splitlines(keepends=True)[o['first']-1:o['last']]))==o['span']
    anchors.append([o['path'],o['first'],o['last']])
assert anchors==[['inputs/36315.txt',1,6],['inputs/36313.txt',4,4]]
assert load(d/'end.json')['result']['text']==text
assert '12:37:20' in sources['inputs/36315.txt'] and 'i>18.7' in sources['inputs/36315.txt']
result['legacy']=dict(line=24,token='2.4米自12:37',match=match,errors=errors,refs=refs,anchors=anchors,author_use_count=len(inspection['uses']),one_space_counterfactual_errors=[])
print(json.dumps(result,ensure_ascii=False,indent=1))
