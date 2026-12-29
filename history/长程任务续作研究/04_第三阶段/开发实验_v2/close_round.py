"""Freeze the second development protocol as a process diagnostic. Never read delivery grades."""
from lanes import *
from incident import inspect_technical
from cycling import detail
def close():
    lk=verify2()
    assert not (ROOT/'masked').exists()
    with mutex('Q'),mutex('G'):
        for m in 'QG':lane_audit(lk,1,m,10)
        lane_audit(lk,1,'G',36)
        allrows=[]
        for m in 'QG':
            entries=[]
            for p in sorted((OUT/m).glob('*/*/state.json')):
                c,k=p.parts[-3:-1]
                assert (p.parent/'final.json').exists()
                v=inspect_technical(m,c,k);v['telemetry']=detail(m,c,k)
                entries.append(v)
            assert set((z['code'],z['case']) for z in entries)==set(map(tuple,lk['schedule']['1'][m][:len(entries)]))
            first=[d for d in entries if d['case'].endswith('1')]
            assert len(first)==8 and sum(z['status']=='done' for z in first)==(3 if m=='Q' else 8)
            print(m,len(entries),sum(v['steps'] for v in entries),sum(v['tokens'] for v in entries),round(sum(v['seconds'] for v in entries),1),dict(Counter(v['status'] for v in entries)))
            allrows.extend(entries)
        files={str(p.relative_to(ROOT)):sha(p.read_bytes()) for r in (QC,OUT) for p in sorted(r.rglob('*.json'))}
        p=ROOT/'technical-close.json'
        put(p,dict(utc=read(p)['utc'] if p.exists() else utc(),memo=sha((ROOT/'首轮运行核查.md').read_bytes()),signature=signature(),rows=allrows,files=files))
        print(sha(p.read_bytes()))
if __name__=='__main__':close()
