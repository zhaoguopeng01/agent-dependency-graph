"""Only offline operations. Child processes and socket connections disabled inside checks."""
import sys, os, json
from pathlib import Path
from time import perf_counter

HERE=Path(__file__).resolve().parent
os.chdir(HERE)
sys.dont_write_bytecode=True
def offline(event,args):
    if event in ('socket.connect','socket.getaddrinfo','subprocess.Popen','os.system','os.posix_spawn'):
        raise RuntimeError('offline: '+event)
    if event=='open' and isinstance(args[0],(str,bytes)) and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
        if HERE not in Path(os.fsdecode(args[0])).resolve().parents:
            raise RuntimeError('read-only source: '+str(args[0]))
sys.addaudithook(offline)
if not __debug__:
    raise RuntimeError('assertions required')

def store(name,obj):
    p=HERE/'output'/(name+'.json')
    raw=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():
        assert raw==p.read_bytes(),p
    else:
        with p.open('xb') as f:f.write(raw)

def main(phase):
    t=perf_counter()
    if phase=='0':
        from checks.check_compat import run
        store('compat',run())
    elif phase in ('1a','1b'):
        assert Path('output/compat.json').is_file()
        from checks.check_a import structural,cumulative
        if phase=='1a':
            store('pilot',structural(True))
        else:
            a=json.loads(Path('output/pilot.json').read_bytes())
            b=structural(False)
            assert a['stats']['complete']+b['stats']['complete']==162
            store('rules',b)
            store('sums',cumulative())
    elif phase=='1c':
        from checks.check_fields import run
        store('groups',run())
        from checks.check_e import run
        store('e',run())
    elif phase in ('2dev','2lvk'):
        from checks.check_lvk import run
        store('lvk_'+phase,run('dev' if phase=='2dev' else 'all'))
    elif phase=='2air':
        from checks.check_air import run
        for end in (3,19,46,89,96):print(run(end)['counts'])
    elif phase=='2checks':
        from checks.check_integrity import run,aliases
        store('controlled',run())
        store('identity',aliases())
    elif phase=='2patch':
        from checks.check_patch import run
        store('patch',run())
    elif phase=='cost':
        from checks.check_costs import run
        run()
    elif phase=='2t01':
        from checks import check_t01
        sys.argv=[sys.argv[0]]
        check_t01.main()
    else:
        raise ValueError(phase)
    print('verified',phase,round(perf_counter()-t,3),'s')
if __name__=='__main__':main(sys.argv[1])
