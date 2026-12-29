from act5 import *
def finish(j,save=False):
    d=FOLDER/f'b{j}'
    mask(j,False)
    blind=read(d/'blind.json')
    key=read(d/'key.json')
    grades=read(d/'judge.json')
    assert grades.keys()==key.keys()==blind.keys()
    ids=[];rows=[]
    for k in BATCH[j-1]:
        r=step(k,False)
        for i,z in r['unique'].items():
            assert z['bill']['request_sha256']==i
            ids.append(z['bill']['thread'])
        for a,p in r['arms'].items():
            code,=[c for c,(no,arms) in key.items() if no==k and a in arms]
            u=r['unique'][p['request']];bill=u['bill'];w=u['work']
            g=grades[code]
            assert type(g['pass']) is bool and g['action'] and g['risk']
            assert blind[code]['交付']==w
            rows.append(dict(k=k,arm=a,code=code,passed=g['pass'],request=p['request'],origin=u['origin'],
                             n=r['segments'],selected=len(p['selected']),removed=len(p['removed']),package=p['package'],
                             **{x:bill[x] for x in ['count','input','output','wall','retries']}))
    assert len(ids)==len(set(ids))
    out=dict(batch=j,pin=digest(PIN),judge=digest(d/'judge.json'),data={str(k):digest(path(k)) for k in BATCH[j-1]},
             proceed=all(x['passed'] and not x['removed'] for x in rows),rows=rows)
    if save:put(d/'gate.json',out)
    assert read(d/'gate.json')==out
    return out
if __name__=='__main__':
    j=int(sys.argv[1]);assert plan()==read(PIN)
    result=finish(j,'--save' in sys.argv)
    print('proceed',result['proceed'],[(x['k'],x['arm'],x['passed']) for x in result['rows']])
