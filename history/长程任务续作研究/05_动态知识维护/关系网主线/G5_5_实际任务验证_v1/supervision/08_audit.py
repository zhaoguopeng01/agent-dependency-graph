"""Recheck score packets, registrations and reference counts after all 12 deliveries."""
from pathlib import Path as P
from collections import Counter
import json,re,runpy
sup=P(__file__).resolve().parent
q=runpy.run_path(str(sup/'03_trace.py'));load=q['load'];h=q['h']
base=sup.parent;live=base/'run/live';logs=base/'logs'
trace=load(sup/'08_trace.json')
assert trace[:10]==load(sup/'04_B1.json')+load(sup/'06_B2.json')+load(sup/'07_T5.json')
prior=load(sup/'07_partial.json')
assert trace[10]==prior['R6']
assert all(trace[11]['readers'][0][k]==v for k,v in prior['A6'].items())
report={};score=[]
for k in range(1,4):
    m=load(logs/f'blind{k}.json')
    assert set(m)==set('XY') and set(m.values())=={'R','G'}
    b=base/f'score/B{k}';first=2*k-1
    rules=[r for r in (base/'task/rubric.md').read_text().splitlines() if r.startswith((f'**T{first}*',f'**T{first+1}*','**每一期')) or k==3 and r.startswith('**V')]
    assert (b/'rule.md').read_text()=='\n\n'.join(rules)
    files=0;originals=0;expanded=0
    for t in range(1,2*k+1):
        docs=q['contents'](t)[0]
        if t>=first:
            assert docs=={str(f.relative_to(b/str(t))):f.read_text() for f in (b/str(t)/'inputs').glob('*.txt')}
            originals+=len(docs)
        for alias,group in m.items():
            d=live/group/str(t);a=b/alias
            assert (d/'record.md').read_bytes()==(a/f'T{t}.md').read_bytes()
            assert (d/'write/answer.tsv').read_bytes()==(a/f'T{t}.tsv').read_bytes()
            files+=2
            if t<first:continue
            parts=[]
            for n,row in enumerate((d/'write/answer.tsv').read_text().splitlines(),1):
                line,refs=row.split('|');parts.append(f'{alias}{t}.{n} {line} | {refs}')
                for ref in ([] if refs.strip()=='-' else refs.split(',')):
                    key,lo,hi=re.fullmatch(r'(\d+):(\d+)-(\d+)',ref.strip()).groups()
                    src=docs[f'inputs/{key}.txt'].splitlines()
                    for x in range(int(lo),int(hi)+1):
                        if src[x-1].strip():parts.append(f'{key}.{x} {src[x-1]}')
            assert '\n'.join(parts)==(a/f'T{t}_support.txt').read_text()
            expanded+=1
    score.append(dict(batch=k,mapping=m,score_inputs=originals,records=files,expanded=expanded,
                 judge=h(b/'judgement.md'),support=h(b/'support.md')))
report['scoring']=score
comp=load(logs/'comparison6.json')
e=Counter()
for t in range(2,7):
    d=live/'G'/str(t);prev=d.parent/str(t-1)
    labels=load(logs/f'labels{t}.json')['main']
    actual=load(d/'advice.json')['items'];delta=load(logs/f'delta{t}.json')
    assert len(labels)==len(actual)==len(delta)
    a=load(d/'action/input.json')['packet']
    old=load(prev/'inspect.json')['uses']
    assert len(old)==len(a['items'])==len(labels)
    for i,(ref,item,decl) in enumerate(zip(labels,a['items'],old,strict=True),1):
        for r,o in zip(item['declared'],decl['origins'],strict=True):
            assert all(r[k]==o[k] for k in ('path','first','last','stage','read','declared'))
            assert q['digest'](a['evidence'][r['evidence']]['text'])==o['head'] and r['same_text_now']
            e['exact_origins']+=1
        reference=dict(S='stable',F='refreshed',P='replace',R='rule',C='change',U='uncertain')[ref]
        v=actual[f'd{i}'];mode=v['basis']['mode'] if v['status']=='keep' else v['status']
        expected='keep' if ref in 'SFR' else reference
        z=delta[i-1]
        assert z['item']==f'd{i}' and z['reference']==reference and z['actual']==mode
        assert z['decision']==(expected==v['status']) and z['same']==(mode==reference)
        e['same_action']+=z['decision'];e['same_both']+=z['same'];e['reviewed']+=1
        e['explicit_change']+=ref=='C';e['change_found']+=ref=='C' and mode=='change'
        e['extra_change']+=ref!='C' and mode=='change';e['deferred']+=mode=='uncertain'
    e['items_round2']+=len(load(d/'basis/input.json')['packet']['items'])
assert e['exact_origins']==741
assert all(comp['totals'][k]==v for k,v in e.items() if k!='exact_origins')
report['reference']=e
for g in ('G','R'):
    r=[s for s in trace if s['arm']==g]
    report[g]={k:sum(v[k] for v in r) for k in ['lines','labels','direct_ranges']}
    report[g]['ranges_not_fully_opened']=sum(len(v['nonblank_gaps']) for v in r)
    report[g]['roles']=sum(len(v['readers']) for v in r)
    report[g]['reads']=sum(x['reads'] for v in r for x in v['readers'])
    report[g]['all_run_files_bytes']=sum(p.stat().st_size for p in (live/g).rglob('*') if p.is_file())
for t,n in [(4,24),(5,43),(6,83)]:
    d=live/'G'/str(t);ins=load(d/'inspect.json')
    assert ins['errors']==['unknown or ambiguous: 2.4米自12']
    assert (d/'record.md').read_text().splitlines()[n-1]==(live/'G/4/record.md').read_text().splitlines()[23]
    u=ins['uses'][n-1]
    assert [(o['path'],o['first'],o['last']) for o in u['origins']]==[('inputs/36315.txt',1,6),('inputs/36313.txt',4,4)]
    if t<6:
        ad=load(d.parent/str(t+1)/'advice.json')['items'][f'd{n}']
        assert ad['status']=='keep' and ad['basis']['mode']=='stable'
report['legacy_GMG']={'lines':[24,43,83],'incoming_reviews':['keep/stable','keep/stable']}
print(json.dumps(report,ensure_ascii=False,indent=1))
