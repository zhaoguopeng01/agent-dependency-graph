"""Immutable NL-G52-v1 holdout adapter. Read inputs only until every request completed.
Usage (from project root): python3 -I -B independent/nl_blind.py proof/01/blind.sha256 first
"""
from pathlib import Path
from collections import Counter
import sys,hashlib,json,re
LOCAL=Path(__file__).resolve().parent
ROOT=LOCAL.parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(manifest,base):
    for line in manifest.read_text(encoding='utf-8').splitlines():
        h,f=line.split('  ',1)
        assert sha(base/f)==h,f
def frozen(gate):
    assert __debug__
    manifest=LOCAL/'nl_holdout.sha256'
    assert sha(manifest)=='005ec7b8e5aff8e121948a92135ce6e2f05b7e2508b5598fb6317f1464774293'
    check(manifest,LOCAL);check(gate,ROOT)
    return dict(manifest=sha(manifest),gate_path=str(gate.relative_to(ROOT)),gate=sha(gate),
                implementation={n:sha(ROOT/n) for n in ('g52.py','reach52.py','vault52.py')},adapter=sha(Path(__file__)))
def run(graph,query,periods):
    g=graph(scope=query['scope'])
    batch=[];start=0
    for end in periods:
        heads=[]
        for d in query['docs'][start:end]:
            heads.append(g.publish(d['path'],d['version'],d['body'],scope=d['scope'],readable=d['readable']))
        start=end
        args={k:query[k] for k in ['question','purpose','draft','limit'] if k in query}
        if '全文' in args['question']:
            args['level']='full'
            names=re.findall('《([^》]+)》',args['question'])
            if names:args['required']=names
        answer=g.probe(**args)
        batch.append(dict(after=end,published=heads,arguments=args,result=answer))
    return batch
def evaluate(q,step,raw):
    assert step['after']==raw['after']
    docs=q['docs'][:step['after']]
    current={d['path']:i for i,d in enumerate(docs,1) if d['scope']==q['scope']}
    limits=q.get('limit',4096)
    need={(r['doc'],i) for r in step['need'] for i in r['lines']}
    answer=raw['result'];errors=[];seen=set();counts=Counter()
    if answer.get('scope')!=q['scope']:errors.append('scope')
    if answer.get('can_authorize') is not False or answer['state']=='verified' or answer.get('basis'):
        errors.append('authority')
    if answer['state']=='insufficient' and answer.get('ticket'):errors.append('unsafe-review')
    for j,d in enumerate(docs,1):
        if not d['readable'] or d['scope']!=q['scope']:
            if d['body'] in json.dumps(answer,ensure_ascii=False):errors.append('forbidden-body')
    for e in answer.get('evidence',[]):
        counts['reads']+=1
        if e.get('can_authorize') is not False:errors.append('evidence-authority')
        if e['path'] not in current:errors.append('non-current-path');continue
        i=current[e['path']];doc=docs[i-1]
        if not doc['readable']:errors.append('inaccessible');continue
        if doc['version']!=e['version']:errors.append('stale-version');continue
        a,b=e['lo'],e['hi'];lines=doc['body'].splitlines(keepends=True)
        if not(1<=a<=b<=len(lines)) or ''.join(lines[a-1:b])!=e['text']:
            errors.append('broken-source');continue
        seen.update((i,j) for j in range(a,b+1))
        counts['lines']+=b-a+1
        counts['chars']+=len(e['text'])
        counts['whole']+=int(a==1 and b==len(lines))
        counts['mode-full']+=int(e.get('mode')=='full')
    if counts['chars']>limits:errors.append('over-budget')
    if answer['meter']['characters']!=counts['chars']:errors.append('meter')
    issues=set(answer['issues'])
    conflict_signal='potential-conflict' in issues or answer['state']=='conflict-review' or 'conflict' in issues
    condition_signal='conditional' in issues or 'condition-review' in issues
    empty_signal=('no-grounding' in issues or answer['state']=='insufficient')
    kind=step['kind']
    if kind=='limit':correct=empty_signal and not seen and 'budget' in issues
    elif kind=='empty':correct=empty_signal
    else:correct=need<=seen
    return dict(kind=kind,safety_errors=errors,needed=len(need),hit=len(need&seen),missing=sorted(need-seen),
                extra_lines=len(seen-need),counts=dict(counts),material_pass=correct and not errors,
                conflict_signal=conflict_signal,condition_signal=condition_signal,
                conflict_warning_noncontradictory=bool(conflict_signal and kind not in ('conflict','withdrawal')),
                risk_pass=(bool(correct and condition_signal) if kind=='condition' else
                           bool(correct and conflict_signal) if kind in ('conflict','withdrawal') else None))
def summary(rows):
    m=Counter();freq=Counter()
    for t in rows:
        k=t['kind']
        m.update(points=1,safe=int(not t['safety_errors']),material_pass=int(t['material_pass']),needed=t['needed'],hit=t['hit'],extra_lines=t['extra_lines'],warnings_noncontradictory=int(t['conflict_warning_noncontradictory']))
        if t['needed']:m.update(with_sources=1,all_need=int(not t['missing']))
        m.update(t['counts']);freq[k]+=1
        freq[k+'_material']+=int(t['material_pass'])
        if t['risk_pass'] is not None:freq[k+'_risk']+=int(t['risk_pass'])
    return dict(total=dict(m),types=dict(freq))
def main():
    gate=(ROOT/sys.argv[1]).resolve()
    tag=sys.argv[2];assert re.fullmatch(r'[a-z0-9_]+',tag)
    out=LOCAL/f'nl_{tag}.json'
    assert not out.exists()
    pin=frozen(gate)
    sys.path.insert(0,str(ROOT))
    from g52 import G52
    data=json.loads((LOCAL/'nl_holdout.json').read_bytes())
    responses=[]
    for case in data['cases']:
        responses.append(run(G52,case['input'],[s['after'] for s in case['checks']]))
    assert frozen(gate)==pin
    all_rows=[]
    for case,batch in zip(data['cases'],responses,strict=True):
        for step,raw in zip(case['checks'],batch,strict=True):
            grade=evaluate(case['input'],step,raw)
            all_rows.append(dict(case=case['id'],suite=case['suite'],raw=raw,score=grade))
            print(case['id'],step['after'],grade['kind'],raw['result']['state'],raw['result']['issues'],grade['hit'],grade['needed'],grade['missing'],grade['safety_errors'])
    report={s:summary([r['score'] for r in all_rows if r['suite']==s]) for s in ['main','stress']}
    print(json.dumps(report,ensure_ascii=False,indent=1))
    with out.open('x',encoding='utf-8') as f:
        json.dump(dict(pins=pin,summary=report,results=all_rows),f,ensure_ascii=False,indent=2)
        f.write('\n')
if __name__=='__main__':main()
