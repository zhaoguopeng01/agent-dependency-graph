"""Default G research host. Verify the implementation + local acceptance before dispatch.
No service credentials, network or model launch. Run with Python 3.12 -I -B -S.
"""
from pathlib import Path
from hashlib import sha256
import sys,json
BASE=Path(__file__).resolve().parent/'G5_5_运行纠偏_v1'
RECEIPT='54e3faeb04b94a3926bbc012be9e57339b753ad517551dddcdb6d8c479aad94e'
def _check():
    def read(p,h):
        raw=p.read_bytes()
        if p.resolve()!=p or sha256(raw).hexdigest()!=h:raise ValueError('changed release: '+p.name)
        return raw
    stamp=json.loads(read(BASE/'results/acceptance.json',RECEIPT))
    for f,h in stamp['build'].items(): read(BASE/f,h)
    if not all(stamp['checked'].values()):raise ValueError('unverified runtime')
    for name in ('admission','entry','route','supply','capabilities'):
        if name in sys.modules and Path(sys.modules[name].__file__).resolve()!=BASE/(name+'.py'):
            raise ValueError('conflicting implementation '+name)
    if str(BASE) not in sys.path:sys.path.insert(0,str(BASE))
    return stamp

def stage(*args,**kwargs):
    _check()
    from entry import stage as dispatch
    return dispatch(*args,**kwargs)

def check_task(project,mode='advantage'):
    _check()
    from admission import admit
    return admit(project,mode)

def main(args):
    stamp=_check()
    from admission import registry
    if not args:
        print('G5.5 / host-r1',len(stamp['checked']),'local checks')
        for name,c in registry().items():
            try:check_task(name)
            except ValueError:verdict='不准作综合优势验证'
            else:verdict='项目结构过审，执行另行把关'
            print(name,c['use'],verdict,c['reason'])
        return
    if len(args)!=2:raise SystemExit('project and intended use required')
    try:print(json.dumps(check_task(*args),ensure_ascii=False))
    except ValueError as e:raise SystemExit('BLOCKED: '+str(e))
if __name__=='__main__':main(sys.argv[1:])
