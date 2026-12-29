"""Read only protocol telemetry from prior closed interactions; never write to the running experiment."""
from handback import *
def test_one(p):
    z=read(p);start=z['start']['work_hash'];last=0
    u=seconds=0;tracker=Progress()
    for j in range(1,z['steps']+1):
        d=p.parent/f'step{j:03d}';a=read(d/'action.json');cost=read(d/'usage.json')
        u+=cost['input']+cost['output'];seconds+=cost['wall']
        tracker.update(a['action'],a['observation'],start,a['work_hash'],a['invalid'],a['sent']>last)
        start=a['work_hash'];last=a['sent']
        if a['action']['status']=='done' and last==z['start']['pages']:return [z['model'],'none',j,z['steps'],0]
        cause=tracker.next(last,z['start']['pages'],u,seconds)
        if cause:
            return [z['model'],cause,j,z['steps'],round(z['cost']['wall']-seconds,2)]
    return [z['model'],'none',j,z['steps'],0]
if __name__=='__main__':
    vals=[test_one(p) for p in sorted((ROOT.parent/'开发实验_v2/runs').glob('*/*/*/final.json'))]
    for m in 'QG':
        boxes=[v for v in vals if v[0]==m]
        print(m,len(boxes),dict(Counter(v[1] for v in boxes)),sum(v[-1] for v in boxes))
        if m=='Q':print([i[1:4] for i in boxes])
