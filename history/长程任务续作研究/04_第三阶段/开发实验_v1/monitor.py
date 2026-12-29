"""Read-only process diagnostics. No outcome comparisons."""
from bridge import *
from collections import Counter
from datetime import datetime
def status(batch):
    now=datetime.now(timezone.utc)
    total=0
    for m in 'QG':
        roots=[ROOT/'runs'/m/f'{d}{batch:02d}' for d in 'ST']
        count=[];cost=[];active=[]
        for r in roots:
            count.extend(read(p) for p in r.glob('*/final.json'))
            cost.extend(read(p) for p in r.glob('*/step*/usage.json'))
            for p in r.glob('*/step*/try*/start.json'):
                if not (p.parent/'answer.json').exists() and not (p.parent/'transport.json').exists():
                    active.append([p.parts[-5],p.parts[-4],p.parts[-3],int((now-datetime.fromisoformat(read(p)['utc'])).total_seconds())])
        total+=len(count)
        print(m,len(count),'of 36',dict(Counter(k['status'] for k in count)),len(cost),'calls',sum(r['input']+r['output'] for r in cost),'tokens',round(sum(r['wall'] for r in cost),1),'sec',sum(k['invalid'] for k in [c['cost'] for c in count]),'malformed, current',active)
    b=ROOT/'masked'/str(batch)
    if (b/'pack.json').exists():print('readings',[(k,len(list((b/k).glob('*/reading.json')))) for k in 'QG'],'of',len(read(b/'pack.json')))
    print('aggregate finished',len(list((ROOT/'runs').glob('*/*/*/final.json'))),'/ 432',utc())
if __name__=='__main__':status(int(sys.argv[1]))
