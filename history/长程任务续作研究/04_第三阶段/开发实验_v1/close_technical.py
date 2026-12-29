"""Freeze the original unfinished run as engineering evidence, including both providers and all turns."""
from incident import *
def close():
    verify2();assert not (ROOT/'masked').exists()
    with mutex('Q'),mutex('G'):
        v=[];bundle={}
        for p in sorted(OUT.glob('*/*/*/state.json')):
            m,c,k=p.parts[-4:-1]
            assert (p.parent/'final.json').exists()
            assert (m=='Q' and k in ['I0','R1','F1']) or (m=='G' and k in ['I0','F1','B1','R1','M1'])
            a=inspect_technical(m,c,k)
            costs=[(read(u),read(u.parent/'action.json')['invalid']) for u in p.parent.glob('step*/usage.json')]
            a.update(output=sum(u['output'] for u,bad in costs),invalid_output=sum(u['output'] for u,bad in costs if bad),
                     invalid_wall=sum(u['wall'] for u,bad in costs if bad),inputs=sum(u['input'] for u,bad in costs))
            v.append(a)
        assert len(v)==14
        for folder in [OUT,QC]:
            for p in sorted(folder.rglob('*.json')):bundle[str(p.relative_to(ROOT))]=sha(p.read_bytes())
        orig=ROOT/'technical-close.json'
        record=dict(utc=read(orig)['utc'] if orig.exists() else utc(),reason=sha((ROOT/'首批技术中止.md').read_bytes()),
                     original_lock=sha(LOCK.read_bytes()),second_lock=sha(REV.read_bytes()),rows=v,files=bundle)
        put(orig,record)
        for m in 'QG':
            entries=[z for z in v if z['model']==m]
            print(m,len(entries),{k:sum(z[k] for z in entries) for k in ['steps','tokens','seconds','output','invalid_output','invalid_wall']},
                  dict(Counter(z['status'] for z in entries)))
        print(sha(orig.read_bytes()))
if __name__=='__main__':close()
