"""Outcome of frozen work, diagnostic forks cannot repair or expand primary denominator."""
from blind import *
PATHS={'T6a':[1,2],'T6b':[1,3],'N2':[4],'H2':[5],'J4':[6],'Science':[7,8,9],'M1':[10,11,12,13],'M2':[14],'M3':[15]}
RC=ROOT/'review'
def scores():
    codes={};by={};masks={}
    for label in ('first','second','science','parent','remaining','repair','carry'):
        verdict=read(RC/(label+'-judge.json'))
        masks[label]=read(RC/(label+'-mapping.json'))
        assert set(masks[label])==set(verdict)==set(read(RC/(label+'-blind.json')))
        table={}
        for code,(k,arms) in masks[label].items():
            row=verdict[code]
            assert type(row['pass'])==bool and row['why'].strip()
            assert code not in codes
            codes[code]=row['pass']
            for arm in arms if type(arms)==list else [arms]:
                table.setdefault(k,{})[arm]=dict(code=code,passed=row['pass'])
        by[label]=table
    for code,r in read(RC/'text-recheck.json').items():
        assert r['pass']==codes[code]
    primary={}
    for block in ('first','second','science','parent','remaining'):
        primary.update(by[block])
    alt={}
    for k,v in primary.items():
        if 'compact' in v:
            assert gate(k).with_name('stop.json').is_file()
            alt[k]=v.pop('compact')
            v['G']=dict(code=f'batches/{k:02d}/stop.json',passed=False)
    assert sorted(primary)==list(range(1,16))
    assert all(set(v)==set(ARMS) for v in primary.values())
    def report(accept,keys,lib=primary,arms=ARMS):
        return {a:[k for k in keys if lib[k][a]['passed'] or (k,a) in accept] for a in arms}
    def result(skip=(),accept=()):
        keys=sorted(set(primary)-set(skip))
        passed=report(accept,keys)
        paths={p:ks for p,ks in PATHS.items() if set(ks)<=set(keys)}
        stories={p:ks for p,ks in paths.items() if not p.startswith('T6')}
        if 'T6a' in paths and 'T6b' in paths:stories['T6']=[1,2,3]
        agg=lambda group:{a:[p for p,ks in group.items() if set(ks)<=set(passed[a])] for a in ARMS}
        return dict(n=len(keys),passed=passed,paths=len(paths),complete=agg(paths),stories=len(stories),whole=agg(stories),
            only_G=sorted(set(passed['G'])-set(passed['F'])),only_F=sorted(set(passed['F'])-set(passed['G'])))
    primary={k:v for k,v in sorted(primary.items())}
    return dict(primary=primary,strict=result(),reason_internal=result(accept=[(6,'F')]),
        omit_default=result(skip=[1,2,3]),omit_M3=result(skip=[15]),
        conservative=result(skip=[1,2,3,15],accept=[(6,'F')]),
        repair=report([],range(1,7),by['repair'],('P','L')),
        carry=report([],[2,3],by['carry'],('P','L')),compact=alt)
if __name__=='__main__':
    x=scores()
    for k,y in x.items():
        if k=='primary':continue
        print(k,y)
    if '--save' in sys.argv:put(ROOT/'outcomes.json',x)
