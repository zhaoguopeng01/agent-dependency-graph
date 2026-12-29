"""Post-run verification. No predictions receive labels, future values or fault probes."""
from collections import Counter
from hashlib import sha256
from cases5 import *
from replay5 import METHODS,replay,encode,scan
from reference5 import expected,validate

def digest(v):return sha256(encode(v).encode()).hexdigest()
class Blocked(Exception):pass

def probe(code,coarse,trace):
    counts=Counter();examples=[]
    for t,row in enumerate(trace):
        now=row['values'];jobs,ends=recipe(code,now,coarse)
        prev=trace[t-1]['values'] if t else {}
        prior=set(now)-jobs.keys()
        for k in row['order']:
            compute=jobs[k]
            assert compute(now.__getitem__)==now[k]
            known=set(row['refs'][k])
            assert known<=prior
            for src in sorted(prior):
                def test(p):
                    if p==src:raise Blocked
                    return now[p]
                try:
                    val=compute(test)
                    assert val==now[k]
                    blocked=False
                except Blocked:blocked=True
                counts['block_probes']+=1
                counts['read']+=blocked
                counts['absent']+=not blocked
                if blocked!=(src in known):
                    counts['missed_read' if blocked else 'extra_read']+=1
                if t and now[src]!=prev[src]:
                    counts['swaps']+=1
                    changed=compute(lambda p:prev[p] if p==src else now[p])!=now[k]
                    predicted=src in trace[t-1]['refs'][k]
                    kind='tp' if changed and predicted else 'fp' if predicted else 'fn' if changed else 'tn'
                    counts[kind]+=1
                    if kind in ('fp','fn'):examples.append([t,src,k,kind])
            prior.add(k)
    return dict(totals=dict(counts),exceptions=examples)

def score(method,frames,truth,full,code,coarse):
    counts=Counter();timeline=[]
    for t,(r,goal,ideal) in enumerate(zip(frames,truth,full,strict=True)):
        d=r['values'];ends=r['ends']
        assert set(ends)==set(goal)
        bad={k for k in ends if d[k]!=goal[k]}
        assert t or not bad
        if method=='full':assert not bad
        if method in ('G5','journal','content'):
            # Results are scored below, not replaced with full recomputations.
            assert set(ideal['values'])==set(d)
        rec=dict(t=t,label=r['label'],changed=r['changed'],ran=r['ran'],bad=sorted(bad),
                 values={k:digest(d[k]) for k in ends},snapshot_bytes=r['snapshot_bytes'])
        if method=='G5':rec['edges']=r['refs']
        counts['total_jobs']+=len(r['ran'])
        counts['writes_bytes']+=r['snapshot_bytes']
        if t:
            prev=frames[t-1]['values']
            oldbad={k for k in ends if prev[k]!=truth[t-1][k]}
            changed={k for k in ends if goal[k]!=truth[t-1][k]}
            stable=set(ends)-changed
            ran=set(r['ran'])&set(ends)
            caused=[];older=[]
            jobs,_=recipe(code,d,coarse)
            for k in sorted(bad&ran):
                # Repair only the direct inputs to a bad recomputation; never its output.
                wrong=[p for p in r['refs'].get(k,[]) if d[p]!=ideal['values'][p]]
                if wrong and jobs[k](lambda p:ideal['values'][p] if p in wrong else d[p])==goal[k]:
                    caused.append(k)
                    historical=[p for p in wrong if p not in r['ran'] and prev[p]!=full[t-1]['values'][p]]
                    if historical and jobs[k](lambda p:ideal['values'][p] if p in historical else d[p])==goal[k]:
                        older.append(k)
            by={'due':changed,'stable':stable,'miss':bad&changed,'miss_untouched':bad&changed-ran,
                'extra':stable&ran,'extra_correct':stable&ran-oldbad,'harm':stable&bad-oldbad,
                'stable_wrong':stable&bad&oldbad,'old_wrong_again':bad&oldbad,
                'old_wrong_carried':{k for k in bad&oldbad if d[k]==prev[k] and k not in ran},
                'new_wrong':bad-oldbad,'recovered':oldbad-bad,'input_induced':caused,
                'prior_input_induced':older,'terminal_runs':ran}
            counts.update({k:len(v) for k,v in by.items()})
            counts.update(dict(changes=1,correct_periods=int(not bad),wrong=len(bad),
                               jobs=len(r['ran']),potential=len(r['order'])))
            rec.update({k:sorted(v) for k,v in by.items()})
        timeline.append(rec)
    counts['last_bytes']=frames[-1]['snapshot_bytes']
    assert counts['miss']+counts['stable_wrong']+counts['harm']==counts['wrong']
    assert counts['new_wrong']+counts['old_wrong_again']==counts['wrong']
    return dict(totals=dict(counts),timeline=timeline)

def trial(code,coarse=False,n=None):
    # Each prediction is run from its own previous checkpoint before opening gold.
    data={m:replay(code,m,coarse,n) for m in METHODS}
    truth=expected(code)[:n]
    full=data['full']
    assert len(full)==len(truth)
    methods={m:score(m,rows,truth,full,code,coarse) for m,rows in data.items()}
    for g,l in zip(data['G5'],data['journal'],strict=True):
        assert g['refs']==l['refs']
        assert set(g['ran'])==set(l['ran'])
    # Independent denial and value probes use the clean calculation context.
    base=[{**r,'refs':g['refs']} for r,g in zip(full,data['G5'],strict=True)]
    return dict(code=code,coarse=coarse,n=len(truth),methods=methods,edges=probe(code,coarse,base))

def check(rep):
    ed=rep['edges']['totals'];assert not ed.get('missed_read') and not ed.get('extra_read')
    assert ed['block_probes']==ed['read']+ed['absent']
    assert ed['swaps']==sum(ed.get(k,0) for k in ('tp','fp','fn','tn'))
    for m,a in rep['methods'].items():
        r=a['totals']
        assert r['due']+r['stable']==r['changes']*len(a['timeline'][0]['values'])
        assert r['extra']<=r['stable']
        if m=='full':assert r['wrong']==0
def run(code,coarse=False,n=None,saving=False):
    report=trial(code,coarse,n)
    check(report)
    print(code,'whole' if coarse else 'parts',report['n'],report['edges']['totals'],flush=True)
    for k,r in report['methods'].items():
        print(k,*(r['totals'][v] for v in ('due','miss','extra','harm','wrong','old_wrong_carried','prior_input_induced','jobs','last_bytes')),flush=True)
    if saving:
        dest=HERE/(code+('_whole' if coarse else '')+'.json')
        with dest.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=1)
    return report
if __name__=='__main__':
    import sys
    validate()
    for code in sys.argv[1:]:
        for coarse in ([False,True] if code in PKG else [False]):
            run(code,coarse)
