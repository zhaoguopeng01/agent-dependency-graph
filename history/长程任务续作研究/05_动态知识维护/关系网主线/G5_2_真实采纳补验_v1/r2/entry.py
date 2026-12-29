"""Only the loopback test driver. Never open real APIs, use a login or change an app."""
from pathlib import Path
import sys,os,json,hashlib,re,subprocess,concurrent.futures,time
P=Path(__file__).resolve().parent
ROOT=P.parent
sys.path[:0]=[str(P),str(ROOT/'lab'),str(ROOT),str(ROOT/'repair')]
from batch import freeze,sha,CASES
from runtime52 import configure_offline
D=ROOT/'proof/07'
def code():
    return {**freeze(),**{k:sha(ROOT/k) for k in ['lab/verify_lab.py','repair/flow52.py','repair/equal52.py','repair/综合补查约定.md']},
       **{str(p.relative_to(ROOT)):sha(p) for p in sorted(P.glob('*')) if p.suffix in ('.py','.md')}}
def save(p,v):
    with p.open('x') as f:json.dump(v,f,indent=1,ensure_ascii=False)
def run(stage,label,part):
    configure_offline()
    import suite
    return suite.run(stage,label+'_'+part,CASES[part])
def main(stage,label,what):
    assert __debug__ and re.fullmatch('[a-z0-9_]+',label)
    assert what in ('flow','equal','chain','negative','batch',*CASES.keys())
    assert re.fullmatch(r'/private/tmp/g52build_[A-Za-z0-9]{8}',stage)
    os.umask(0o077)
    if what in CASES:
        assert json.loads((D/(label+'_r2.json')).read_text())['pins']==code()
        if not run(stage,label,what):raise SystemExit(1)
        return
    then=code()
    save(D/(label+'_r2.json'),dict(mode=what,pins=then))
    if what=='batch':
        save(ROOT/'proof/03'/(label+'_pins.json'),freeze())
        def go(part):
            return subprocess.run([sys.executable,'-I','-B',str(P/'entry.py'),stage,label,part],
                    cwd=ROOT,stdin=subprocess.DEVNULL).returncode
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(go,CASES))
        if any(statuses):raise RuntimeError('failed area '+repr(statuses))
    else:
        configure_offline()
        if what=='flow':
            from flow52 import main as execute
        elif what=='equal':
            from equal52 import main as execute
        elif what=='chain':
            from chain52 import main as execute
        elif what=='negative':
            from negatives52 import main as execute
        execute(stage,label)
    if code()!=then:raise RuntimeError('Qualification input changed')
    save(D/(label+'_closed.json'),dict(mode=what,pins=then))
if __name__=='__main__':main(*sys.argv[1:])
