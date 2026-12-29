"""Read-only, post-prediction scoring. No input generation or delivery."""
from collections import Counter
from functools import lru_cache
from itertools import combinations
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent.parent
RC6,RC7,RC10=(ROOT/f'G4_rc{i}_v1' for i in (6,7,10))
sys.path.insert(0,str(RC10))
from clause10 import ClauseEvidenceIndex
from edges10 import bound_receipt
import revise7

DOCS=('9','13','wrong2')
STAGES=('semantic','priority','reviewable','all')
DEF=('明确','模糊','不成立','未判')
EVENTS=('影响','无影响','关系不成立','未判')

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def expect(ok,msg):
    if not ok:raise ValueError(msg)

def archived():
    return {k:read(RC6/f'semantic/{k}/record.json')['edges'] for k in DOCS}

def reverse(p):
    return p[0],p[2],p[1]

def serial(keys):
    return [list(p) for p in sorted(keys)]

@lru_cache(None)
def _frames():
    x=read(RC6/'prediction.lock.json')['positions']
    expect(x['wrong3']['analysis']['frames']==x['wrong2']['analysis']['frames'],'inconsistent drafts')
    return {k:x[k]['analysis']['frames'] for k in DOCS}

def _predict(predictions):
    """Adapt just the supplied edges and raw rc6 inputs without consulting labels."""
    expect(isinstance(predictions,dict) and set(predictions)==set(DOCS),'require exactly 3 draft IDs')
    result={stage:set() for stage in STAGES}
    flagged=set();bg=set();typed={}
    index=ClauseEvidenceIndex()
    for k,frames in _frames().items():
        supplied=predictions[k]
        expect(isinstance(supplied,list),'expected a list of directions')
        rows=[(r['key'],r['span'][2],r['block']) for r in frames]
        units=[(a,b,i==0 or rows[i-1][2]!=c) for i,(a,b,c) in enumerate(rows)]
        doc=index.update(k,units,bound_receipt(rows,supplied),extractor='score11')
        for e in supplied:
            key=k,e['src'],e['dst']
            result['semantic'].add(key)
            typed[key]=e['kind']
        for e in doc['edges']:
            expect(not e['can_authorize'],'candidate used as authorization')
            key=k,e['src'],e['dst']
            result['all'].add(key)
            if e['tier']=='priority':result['priority'].add(key)
            if e['tier'] in ('priority','review'):result['reviewable'].add(key)
        for ev in ([k,'wrong3'] if k=='wrong2' else [k]):
            current,_=revise7.prior(int(ev) if ev.isdigit() else ev)
            z=index.event_review(k,doc['version'],current)
            for alert in z['alerts']:
                expect(not alert['can_authorize'],'alert used as authorization')
                key=ev,alert['src'],alert['dst']
                flagged.add(key)
                if alert['tier']=='context':bg.add(key)
    return result,flagged,bg,typed

def _key(r):
    return str(r['k']),r['src'],r['dst']

@lru_cache(None)
def _reference():
    refs=read(RC6/'scores.json')['relations']
    checks=read(RC6/'pair_check/result.json')['pairs']
    cases=read(RC7/'r1.scores.json')['direction']['items']
    gold={_key(r) for r in refs if r['certain']}
    uncertain={_key(r) for r in refs if not r['certain']}
    pos={(k,r['key']):i for k,rows in _frames().items() for i,r in enumerate(rows)}
    distant={(k,a,b) for k,a,b in gold if abs(pos[k,a]-pos[k,b])>1}
    checked={_key(r):r['judged'] for r in checks}
    impacts={_key(r):r['label'] for r in cases}
    old={_key(r) for r in cases if r['G']}
    actual={p for p,v in impacts.items() if v=='影响'}
    expect((len(gold),len(uncertain),len(distant),len(checked),len(impacts),len(actual))==
           (64,12,42,105,127,40) and not gold&uncertain and len(checked)==len(checks)
           and len(impacts)==len(cases),'reference drift')
    return gold,uncertain,distant,checked,impacts,actual,old

def _counts(keys,labels,options):
    c=Counter(labels.get(p,'未判') for p in keys)
    expect(set(c)<=set(options),'unexpected label')
    return {x:c[x] for x in options}

def _metrics(keys,gold,amb,far,checked):
    missed=gold-keys
    backwards={p for p in missed if reverse(p) in keys}
    both=sum(reverse(p) in keys for p in keys)//2
    reciprocal={p for p in backwards if reverse(p) in gold}
    return dict(directions=len(keys),confirmed_ref=len(keys&gold),distant_ref=len(keys&far),
                ambiguous_ref=len(keys&amb),reverse_only=len(backwards),both_directions=both,
                reverse_only_ref=serial(backwards),reverse_also_reference=len(reciprocal),
                reverse_not_confirmed=len(backwards-reciprocal),missed_ref=serial(missed),
                checked=_counts(keys,checked,DEF),
                unjudged=serial(keys-checked.keys()),by_doc={k:dict(
                    directions=sum(p[0]==k for p in keys),reference=sum(p[0]==k for p in gold),
                    found=sum(p[0]==k for p in gold&keys)) for k in DOCS})

def score(predictions):
    """Strict directed micro-counts over three old drafts followed by event checks."""
    lanes,flagged,bg,_=_predict(predictions)
    gold,amb,far,checked,impacts,actual,old=_reference()
    return dict(reference=dict(confirmed=len(gold),ambiguous=len(amb),distant=len(far),
                               checked=len(checked),events=len(impacts),impacted=len(actual)),
        lanes={k:_metrics(v,gold,amb,far,checked) for k,v in lanes.items()},
        events=dict(n=len(flagged),counts=_counts(flagged,impacts,EVENTS),missed=len(actual-flagged),
                    missed_ref=serial(actual-flagged),background_only=serial(bg),
                    old_rc7r1_symmetric_diff=len(flagged^old),unjudged=serial(flagged-impacts.keys())))

def _stability(runs,reference):
    always=set.intersection(*runs);ever=set.union(*runs)
    votes=Counter(p for run in runs for p in run)
    hist=Counter(votes[p] for p in reference)
    pairwise=[]
    for i,j in combinations(range(len(runs)),2):
        left,right=runs[i],runs[j]
        flips={p for p in left-right if reverse(p) in right-left}
        pairwise.append(dict(rounds=[i+1,j+1],intersection=len(left&right),union=len(left|right),
            jaccard=round(len(left&right)/len(left|right),6) if left|right else None,flips=len(flips)))
    scores=[p['jaccard'] for p in pairwise if p['jaccard'] is not None]
    return dict(n=len(runs),sizes=list(map(len,runs)),intersection=len(always),union=len(ever),
        jaccard=round(len(always)/len(ever),6) if ever else None,
        pairwise=pairwise,mean_pairwise=round(sum(scores)/len(scores),6) if scores else None,
        reference=len(reference),confirmed_each=[len(r&reference) for r in runs],
        confirmed_all=len(always&reference),confirmed_any=len(ever&reference),
        reference_frequency={str(i):hist[i] for i in range(len(runs)+1)},
        unstable_reference=serial((ever-always)&reference),never_reference=serial(reference-ever))

def stability(predictions):
    """Each element is an independent three-draft prediction set. No bootstrapping."""
    expect(isinstance(predictions,(list,tuple)) and len(predictions)>=2,'need at least two rounds')
    records=[_predict(p) for p in predictions]
    gold,amb,far,checked,impacts,actual,old=_reference()
    lanes={k:_stability([r[0][k] for r in records],gold) for k in STAGES}
    common=set.intersection(*(set(r[3]) for r in records))
    lanes['semantic']['same_kind_all']=sum(len({r[3][p] for r in records})==1 for p in common)
    return dict(lanes=lanes,events=_stability([r[1] for r in records],actual))

if __name__=='__main__':
    q=score(archived())
    for k,v in q['lanes'].items():
        print(k,v['directions'],v['confirmed_ref'],v['distant_ref'],v['reverse_only'],v['checked'])
    print(q['events'])
