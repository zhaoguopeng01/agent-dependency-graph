"""Separate method-independent order review and technical verification of the delivered statements."""
from dispatch3 import *
from survey import candset,stable
def rows(trial):return g.read(BASE/('03'+trial+'.read.json'))['config']['jobs']
def review_output(trial,n):
    X=db()if trial=='a'else whole();folder=dfolder(trial);cfg=g.read(folder/'tasks.json');support=g.read(folder/'support.json')
    qa=g.read(folder/f'qa{n}.json');assert qa['lock']==sha(BASE/('03'+trial+'.read.json'))
    cards=[];checks=[]
    for q in sorted(rows(trial),key=lambda x:x['code']):
        if q['source']!='new'or q['phase']!=n:continue
        k=q['event'];meta=cfg[k];visible={k,*q['prior']}
        z=g.read(ROOT/q['receipt']/'observed.json');assert z['req']==q['sha']
        answer=z['answer'];result=dict(code=q['code'],decision=k,**answer);cards.append(result)
        ptr=answer.get('manifest','')
        cites=set(answer['sources'])|({ptr}if ptr else set())
        assert sorted(cites-visible)==z['unknown']
        eligible=support.get(k,[])
        eligible_in=lambda keys:any(set(y)<=keys for y in eligible)if eligible else ''
        def batch():
            if trial=='a'and k in ('F22464','F22866','F22972','F23176'):
                return candset(X[meta['witness']]['body'])
            if 'target'in meta:return {tuple(u)for u in meta['target']}
            return set()
        target=batch()
        ignored={y.casefold().strip().removeprefix('apache-airflow-providers-')for y in answer.get('exclude',[])}
        listing=candset(X[ptr]['body'])if ptr in visible else set()
        proposed={(p,stable(v))for p,v in listing if p not in ignored}
        checks.append(dict(code=q['code'],decision=k,delivered=eligible_in(visible),cited=eligible_in(cites),
          no_result=z['no_result'],unknown=' '.join(z['unknown']),over=z['over'],target=len(target)if target else '',
          manifest=ptr,n=len(listing),exclude=' '.join(sorted(ignored)),actual=len(proposed),unmatched=' '.join(sorted(ignored-{k0 for k0,v in listing})),
          missing=' '.join(sorted(a+'@'+b for a,b in target-proposed))if target else '',
          surplus=' '.join(sorted(a+'@'+b for a,b in proposed-target))if target else '',
          exact=int(proposed==target)if target else ''))
    file=blind(trial)/f'set{n}.json'
    record(file,cards);text=[]
    for c in cards:
        text.extend(['## '+c['code']+' · '+c['decision'],c['work_order'],'记录引用 '+'、'.join(c['sources'])+
            '　清单 '+(c.get('manifest')or'空')+'　排除 '+('、'.join(c.get('exclude',[]))or '无')])
    freeze(file.with_suffix('.md'),('\n\n'.join(text)+'\n').encode())
    if checks:save_csv(folder/f'checks{n}.csv',checks)
    print(trial,n,len(cards),sha(file),'issues',[(r['code'],r['decision'])for r in checks if r['over']or r['no_result']or r['unknown']or r['unmatched']])
    print('range',[(r['code'],r['decision'],r['actual'],r['target'])for r in checks if r['target']])
    return checks
if __name__=='__main__':review_output(sys.argv[1],int(sys.argv[2]))
