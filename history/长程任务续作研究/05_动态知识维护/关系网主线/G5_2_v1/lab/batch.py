"""Sealed local native qualification and independent after-change reruns. No API."""
from pathlib import Path
import os,sys,subprocess,concurrent.futures,time,re,json,hashlib
HOME=Path(__file__).resolve().parents[1]
CASES={'native':'parity Aread Aread2 Amissing Amissing2 Dread Dread2 Agen Agen2 Dgen Dgen2'.split(),
       'workflow':'Dchanges Dalternatives Dlarge Dcontinuity Dchildren Dfailures Atag Dtag Aplugin Dplugin'.split(),
       'handoff':'Dscience Dscope Dsemantic Drelay Dhold Abatches Dbatches'.split()}
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def freeze():
    paths=['*.py','lab/*.py','build/*.py','build/*.patch','build/*.rs','build/*.json','tests/*.py']
    names=sorted(set(x for expr in paths for x in HOME.glob(expr) if x.name not in ('verify52.py','analyze52.py','verify_lab.py','decision.py','seal52.py')))
    return {x.relative_to(HOME).as_posix():sha(x) for x in names}
def batch(stage,name):
    os.umask(0o077);os.nice(4)
    if not __debug__ or not re.fullmatch('[a-z0-9_]+',name):raise ValueError('bad batch')
    start=freeze()
    path=HOME/'proof/03'/(name+'_pins.json')
    with path.open('x') as f:json.dump(start,f,indent=1)
    def work(part):
        cmd=[sys.executable,'-I','-B',str(HOME/'lab/suite.py'),stage,name+'_'+part,*CASES[part]]
        return subprocess.run(cmd,cwd=HOME,stdin=subprocess.DEVNULL).returncode
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as p:
        results=list(p.map(work,CASES))
    check=freeze()==start
    if not check:raise RuntimeError('implementation changed during run')
    print('sealed',name,sha(path),results)
    return not any(results)
if __name__=='__main__':sys.exit(0 if batch(sys.argv[1],sys.argv[2]) else 1)
