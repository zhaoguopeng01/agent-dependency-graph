"""Frozen legacy conditions only. Do not feed these or reference labels into the live study."""
from run4 import *
from collections import Counter
def measures():
    rows=[]
    for k in [2,3,8,11,12]:
        raw=read(o.spot(k,'G')/'maintain/request.json')['messages'][0]['content']
        d=json.loads(raw.split(o.MNT+'\n',1)[1])
        v=d['本次材料'];cs=d['前次有定位的条件仅供复查']
        assert sorted(c['事项'] for c in cs)==sorted(read(OLD/'candidates.json')[str(k)]['flagged'])
        ev=signals(v,[analyze(x) for x in v['截至当前的原件']])
        s,g=backtest(cs,ev)
        for x in cs:
            key=x['事项']
            rows.append(dict(k=k,key=key,S=s.get(key,[]),G=g.get(key,[])))
    assert digest(P/'legacy/labels.json')=='2766a0fd305f20f9522acd0c6d27355cc0389a541f8f445aab19bc55c572d63a'
    labels={(x['k'],x['key']):x for x in read(P/'legacy/labels.json')}
    assert len(rows)==len(labels)==42
    for r in rows:r['label']=labels[r['k'],r['key']]['label']
    total={a:{z:sum(bool(r[a]) for r in rows if r['label']==z) for z in ['应复查','稳定可沿用','脱离本期','不确定']} for a in ('S','G')}
    return dict(rows=rows,total=total)
if __name__=='__main__':
    m=measures()
    print(m['total'])
    for r in m['rows']:
        if not r['G'] or bool(r['G'])!=bool(r['S']):print(r['k'],r['key'],r['label'],bool(r['S']),bool(r['G']))
    if '--save' in sys.argv:put(P/'migration.json',m)
