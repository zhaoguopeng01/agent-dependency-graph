from units6 import *
FILES=['protocol.md','base6.py','controls6.py','represent6.py','relations6.py','units6.py','freeze6.py']
def inputs():
    return dict(parent=check_parent(),version='G4-rc6',files=signature(FILES),
                data={str(k):digest(run4.saved(k,'G')) for k in TRIALS+MATERIAL+(14,15)})
def build():
    tests=local()
    semantic={};stage={};jobs={}
    for k in K:
        v,c,h=load(k);s=structured(c);copy=[i['source'] for i in s]
        assert copy==c
        res,z=fields5.compute(v,copy,audit=True)
        assert res==fields5.compute(v,c,'scan')[0]
        semantic[str(k)]=dict(input=h,roundtrip=sha(fmt(copy)),frames=s,predictions=res['rows'])
    for k in TRIALS+MATERIAL+(14,15):
        d,n=prior(k);at=len(n.trace);before=n.links_at(at)
        r=infer(d,n);baseline=infer(d)
        assert r==baseline and n.links_at(len(n.trace))==dict(n.links) and n.links_at(at)==before
        trace=n.trace[at:]
        assert all(e['after']['status']=='pending' for t in trace for e in t['patch'])
        summary=locations(r,d['input'],d['refs'])
        stage[str(k)]=dict(analysis=r,locators=summary,log=sha(fmt(trace)),bytes=len(fmt(trace).encode()))
        if k in REAL+(14,15):
            sel=context5.project(k)['r1'] if k in REAL else []
            pa=request(d,r,'P',sel);ga=request(d,r,'G',sel)
            assert ga==request(d,baseline,'G',sel)
            assert all(not p['removed'] and count(p['packet'])<=620 and p['package']<=16384 for p in [pa,ga])
            assert set(r['selected'])<=set(x['key'] for x in d['conditions'])
            jobs[str(k)]={a:{f:v for f,v in rec.items() if f!='prompt'} for a,rec in [('P',pa),('G',ga)]}
    return dict(info=inputs(),tests=tests,structured=semantic,positions=stage,jobs=jobs)
LOCK=ROOT/'prediction.lock.json'
if __name__=='__main__':
    z=build();put(LOCK,z);print(digest(LOCK),len(z['tests']))
    for k,d in z['jobs'].items():print(k,[(a,r['request'][:8],len(r['notes']),len(r['skipped'])) for a,r in d.items()])
