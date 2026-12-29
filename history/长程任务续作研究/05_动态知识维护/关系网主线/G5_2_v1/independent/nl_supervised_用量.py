"""Recompute actual text costs and controlled changes independently of the implementation."""
import json
from collections import Counter
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
def read(name):return json.loads((D/name).read_bytes())
hold=read('nl_holdout.json')
def inspect(row):
    case=next(c for c in hold['cases'] if c['id']==row['case'])
    q=case['input'];t=row['raw']['after']
    step=next(s for s in case['checks'] if s['after']==t)
    desired={(i['doc'],j) for i in step['need'] for j in i['lines']}
    live={d['path']:i for i,d in enumerate(q['docs'][:t],1) if d['scope']==q['scope']}
    visible={k:(i,q['docs'][i-1]) for k,i in live.items() if q['docs'][i-1]['readable']}
    reasons=row['raw']['result']['issues']
    all_visible=sum(len(v['body']) for _,v in visible.values())
    counts=Counter(available=all_visible,zero_limit_visible=all_visible if q.get('limit')==0 else 0)
    output=row['raw']['result']
    assert output['scope']==q['scope'] and output['can_authorize']==False and output['state']!='verified'
    seen=set()
    for ref in output['evidence']:
        source,doc=visible[ref['path']]
        assert doc['version']==ref['version']
        lines=doc['body'].splitlines(keepends=True);a,b=ref['lo'],ref['hi']
        assert ''.join(lines[a-1:b])==ref['text']
        assert not ref['can_authorize']
        counts.update(reads=1,characters=len(ref['text']),whole=int(a==1 and b==len(lines)),full=int(ref['mode']=='full'))
        for n in range(a,b+1):
            key=(source,n)
            if key in desired and key not in seen:counts.update(needed_returned=1,necessary_chars=len(lines[n-1]))
            else:counts.update(extra_lines=1,extra_chars=len(lines[n-1]))
            seen.add(key)
    counts.update(insufficient_chars=counts['characters'] if output['state']=='insufficient' else 0,
                  empty_chars=counts['characters'] if step['kind']=='empty' else 0)
    assert counts['characters']==output['meter']['characters']
    assert counts['reads']==output['meter']['reads']
    assert counts['characters']==counts['necessary_chars']+counts['extra_chars']
    return dict(case=row['case'],phase=t,kind=step['kind'],suite=row['suite'],state=output['state'],signals=reasons,counts=dict(counts))
def compare(target):
    before=read('nl_first.json');after=read(target)
    costs={s:{v:Counter() for v in ['first','later']} for s in ['main','stress']}
    delta=[]
    for a,b in zip(before['results'],after['results'],strict=True):
        pa,pb=inspect(a),inspect(b)
        for f in ['case','phase','kind','suite']:assert pa[f]==pb[f]
        costs[pa['suite']]['first'].update(pa['counts'])
        costs[pa['suite']]['later'].update(pb['counts'])
        if pa!=pb:delta.append(dict(first=pa,later=pb))
    return dict(before=before['pins'],after=after['pins'],costs=costs,changes=delta)
if __name__=='__main__': print(json.dumps(compare(sys.argv[1]),indent=2,ensure_ascii=False))

