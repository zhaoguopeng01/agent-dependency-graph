"""Create shuffled method-hidden copies. No new requests or scoring based on sources not in the packet."""
from live2 import *
BLIND=ROOT/'audit'/'blind2'
def assignments():
    jobs=g.read(LOCK2)['spec']['jobs']
    return {h(('obscure|'+j['sha']).encode())[:9].upper():j for j in jobs if not j['same']}
def prepare(n):
    table=assignments()
    assert len(table)==53
    assert (B2/f'qa{n}.json').exists()
    cards=[]
    for code,q in sorted(table.items()):
        if q['batch']!=n:continue
        z=g.read(home(q)/'observed.json')
        assert z['req']==q['sha']
        cards.append({'code':code,'decision':q['event'],**z['answer']})
    assert len(cards)=={1:17,2:18,3:18}[n]
    record(BLIND/f'set{n}.json',cards)
    lines=[]
    for entry in cards:
        lines.append('## '+entry['code']+' · '+entry['decision'])
        lines.append(entry['work_order'])
        lines.append('记录引用 '+'、'.join(entry['sources'])+'　清单 '+(entry['manifest']or '空')+'　排除 '+('、'.join(entry['exclude'])or '无'))
    freeze(BLIND/f'set{n}.md',('\n\n'.join(lines)+'\n').encode())
    print('prepared',n,len(cards),sha(BLIND/f'set{n}.json'))
def checks(n):
    X=db();plan=cases()
    possible=json.loads((ROOT/'protocols/02.lock.json').read_bytes())['freeze']['allowed']
    out=[]
    for card in g.read(BLIND/f'set{n}.json'):
        q=assignments()[card['code']]
        assert q['batch']==n and q['event']==card['decision']
        x=g.read(home(q)/'observed.json')
        assert x['answer']=={k:y for k,y in card.items()if k not in ('decision','code')}
        d=q['event'];r=plan[d];refs=set(card['sources']);ptr=card['manifest'];refs|={ptr}if ptr else set()
        assert sorted(refs-set(q['prior'])-{d})==x['unknown']
        eligible=possible.get(d,[]);raw=X.get(ptr,{}).get('body','')
        packages=candset(raw);ignored={s.lower().strip().removeprefix('apache-airflow-providers-') for s in card['exclude']}
        target=candset(X[r['witness']]['body']) if d in ('F22464','F22866','F22972','F23176')else set()
        proposed={(k,stable(v))for k,v in packages if k not in ignored}
        out.append(dict(code=card['code'],decision=d,references=' '.join(sorted(refs)),missing_result=x['no_result'],unknown=' '.join(x['unknown']),over=x['over'],
            required=bool(eligible),delivered=bool(set(q['prior'])&set(eligible))if eligible else '',
            cites_support=bool(refs&set(eligible))if eligible else '',
            manifest=ptr,excluded=' '.join(sorted(ignored)),
            n_candidate=len(packages)if target else '',n_proposed=len(proposed)if target else '',
            n_target=len(target)if target else '',miss=len(target-proposed) if target else '',extra=len(proposed-target)if target else '',
            unmatched_omit=' '.join(sorted(ignored-{x[0]for x in packages}))if target else '',
            exact=int(target==proposed) if target else ''))
    save_csv(B2/f'blind_controls{n}.csv',out)
    print('output anomalies',[(r['code'],r['decision'],r['unknown'],r['missing_result'])for r in out if r['unknown']or r['missing_result']or r['over']])
    print('candidate comparisons',[(r['code'],r['decision'],r['n_proposed'],r['n_target'])for r in out if r['n_target']])
if __name__=='__main__':
    n=int(sys.argv[1]);prepare(n);checks(n)
