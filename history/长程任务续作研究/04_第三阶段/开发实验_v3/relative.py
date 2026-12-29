"""Run telemetry, no model-answer content. Includes repeated multi-step patterns."""
from bridge import *
from collections import Counter
def detail(n):
    t=datetime.now(timezone.utc)
    plan=read(ROOT/'priority.lock.json')['schedule'] if (ROOT/'priority.lock.json').exists() else {}
    total=sum(len(q[m]) for q in plan.values() for m in 'QG') if plan else 432
    for m in 'QG':
        ps=[ROOT/'runs'/m/f'{domain}{n:02d}' for domain in 'ST']
        final=[read(d) for r in ps for d in r.glob('*/final.json')]
        line=[m,str(len(final))+'/'+str(len(plan[str(n)][m]) if plan else 36),str(sum(v['steps'] for v in final))+' calls',
              str(sum(v['cost']['invalid'] for v in final))+' bad',str(sum(v['status']!='done' for v in final))+' stops',
              str(round(sum(v['cost']['wall'] for v in final)))+'s']
        for r in ps:
            for a in r.glob('*/state.json'):
                if (a.parent/'final.json').exists():continue
                acts=[];units=0;spent=0;errors=0;pending=0;retry=0
                for s in sorted(a.parent.glob('step*')):
                    if (s/'action.json').is_file():
                        x=read(s/'action.json');u=read(s/'usage.json')
                        acts.append(sha(fmt([x['action']['ops'],x['work_hash'],x['sent'],x['invalid'],x['action']['status']])))
                        units+=u['input']+u['output'];spent+=u['wall'];errors+=int(x['invalid']);retry+=u['retries']
                    for p in s.glob('try*/start.json'):
                        if not (p.parent/'answer.json').exists() and not (p.parent/'transport.json').exists():
                            pending=int((t-datetime.fromisoformat(read(p)['utc'])).total_seconds())
                cycle=''
                for step in range(1,len(acts)//2+1):
                    size=1
                    while (size+1)*step<=len(acts) and acts[-(size+1)*step:-size*step]==acts[-step:]:size+=1
                    if size>1:
                        cycle=f' loop({step}×{size})';break
                line.append(f'{r.name}/{a.parent.name} {len(acts)} steps, bad={errors} {units}t {spent:.0f}+{pending}s{cycle} retry={retry}')
        b=ROOT/'masked'/str(n)
        if (b/'pack.json').is_file():line.append('read '+str(len(list((b/m).glob('*/reading.json'))))+'/'+str(len(read(b/'pack.json'))))
        print(' '.join(line))
    print('total',len(list((ROOT/'runs').glob('*/*/*/final.json'))),'/'+str(total),'core',sum(p.parent.name in ['I0','B1','M1','B2','M2','B3','M3'] for p in (ROOT/'runs').glob('*/*/*/final.json')),'/168',t.strftime('%H:%M:%S'))
if __name__=='__main__':detail(int(sys.argv[1]))
