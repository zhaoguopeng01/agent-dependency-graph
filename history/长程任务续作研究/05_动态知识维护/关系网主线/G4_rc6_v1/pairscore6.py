from pairs6 import *
def tally():
    m=mask();assert read(ROOT/'pair_check/blind.json')==m
    judge=read(ROOT/'pair_check/judge.json')
    a=read(ROOT/'prediction.lock.json')['positions'];q=read(ROOT/'scores.json')
    report=[];impact=[]
    for k,info in m.items():
        g=a[k]['analysis']
        rule={(e['src'],e['dst']) for e in g['edges']}
        sem={(e['src'],e['dst']):e for e in read(ROOT/f'semantic/{k}/record.json')['edges']}
        ref={(e['src'],e['dst']):e for e in q['relations'] if str(e['k'])==k}
        for item in info['candidates']:
            kind,why=judge[item['id']]
            assert kind in ('明确','模糊','不成立') and why
            p=item['src'],item['dst']
            report.append(dict(k=k,**item,rule=p in rule,sol=p in sem,semantic=sem[p]['kind'] if p in sem else None,
                ref=('明确' if ref[p]['certain'] else '模糊') if p in ref else '未列',judged=kind,why=why))
    assert len(judge)==len(report)==len({r['id'] for r in report})
    methods={'rule':lambda x:x['rule'],'sol':lambda x:x['sol'],'both':lambda x:x['rule'] and x['sol'],'union':lambda x:True}
    scores={}
    for key,fn in methods.items():
        r=[z for z in report if fn(z)]
        scores[key]=dict(n=len(r),summary=dict(Counter(z['judged'] for z in r)),
            new=dict(Counter(z['judged'] for z in r if z['ref']=='未列')),
            agree=sum(z['judged']==z['ref']=='明确' for z in r))
    for z in read(ROOT/'semantic/impact.json')['rows']:
        if z['all'] and not z['seed']:
            k='wrong2' if z['k']=='wrong3' else str(z['k'])
            support=[r for r in report if r['k']==k and r['sol'] and r['dst']==z['key'] and r['src'] in a[str(z['k'])]['analysis']['seeds']]
            assert support
            impact.append(dict(k=z['k'],key=z['key'],label=z['label'],links=[r['id'] for r in support],
                  seen_in_first=any(r['ref']=='明确' for r in support),
                  clear=any(r['judged']=='明确' for r in support),
                  both=any(r['ref']==r['judged']=='明确' for r in support)))
    return dict(summary=scores,impact=impact,pairs=report)
if __name__=='__main__':
    r=tally();put(ROOT/'pair_check/result.json',r)
    print(r['summary'])
    print([sum(x[k] for x in r['impact']) for k in ['seen_in_first','clear','both']])
