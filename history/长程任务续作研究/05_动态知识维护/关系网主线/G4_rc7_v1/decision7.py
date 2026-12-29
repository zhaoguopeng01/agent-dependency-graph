from run7 import *
def finish(j,create=False):
    folder=F/f'b{j}'
    batch(j)
    mapping=read(folder/'arm.json');judge=read(folder/'judge.json')
    assert set(judge)==set(mapping)
    rows=[];threads=set()
    for code,(k,keys) in mapping.items():
        verdict=judge[code]
        assert type(verdict['pass']) is bool and type(verdict['strict']) is bool and verdict['reason']
        r=read(F/str(k)/'results.json');token=r['arms'][keys[0]];ans=r['unique'][token]
        t=ans['bill'];assert t['thread'] not in threads
        threads.add(t['thread'])
        for arm in keys:
            assert r['arms'][arm]==token
            row=dict(k=k,arm=arm,code=code,origin=ans['origin'],passed=verdict['pass'],strict=verdict['strict'],request=token)
            row.update({h:t[h] for h in ('input','output','count','wall','retries')})
            rows.append(row)
    proposed=[x for x in rows if x['arm']=='G']
    if j<3:assert all(type(x['material_error']) is bool for x in judge.values())
    proceed=all(x['passed'] and x['strict'] and not judge[x['code']].get('material_error',False) for x in proposed)
    summary=dict(advance=proceed,judge=digest(folder/'judge.json'),batch=j,rows=rows,blind=digest(folder/'blind.json'))
    if create:put(folder/'gate.json',summary)
    assert read(folder/'gate.json')==summary
    return summary
if __name__=='__main__':
    j=int(sys.argv[1]);q=finish(j,'--save' in sys.argv)
    print('proceed',q['advance'],[(r['arm'],r['k'],r['passed'],r['strict']) for r in q['rows']])
