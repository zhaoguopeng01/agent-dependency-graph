"""Replay old black boxes against G55 through process-local dependency injection.
The old files are never rewritten. Test hashes in their printouts are the original ones.
Verify the concrete class executing publish by tracing the actual instance.
"""
import json,sys,tempfile,os,runpy,hashlib,subprocess,types
from pathlib import Path
BASE=Path(__file__).resolve()
ROOT=BASE.parents[1]
OLD=ROOT.parent/'G5_4_v1'
sys.path[:0]=[str(ROOT),str(OLD/'release')]
from source_check import prior,verify,pin,check
from verify_all import registration,validate,TESTS

def inject():
    import g55
    prev=sys.modules['g54']
    swap=types.ModuleType('g54')
    swap.__dict__.update(vars(prev))
    swap.G54=g55.G55
    sys.modules['g54']=swap
    hits=[]
    def probe(frame,event,arg):
        if event=='call' and frame.f_code==g55.G55.publish.__code__:
            check(type(frame.f_locals['self']) is g55.G55,'wrong graph')
            hits.append(frame.f_locals['stage'])
            sys.setprofile(None)
    sys.setprofile(probe)
    return hits
def execute(rel):
    case=OLD/rel
    hits=inject()
    sys.argv=[str(case)]
    runpy.run_path(str(case),run_name='__main__')
    check(hits,'no G55 in '+rel)
def eachstage():
    import cold_replay
    hits=inject()
    result=cold_replay.stage(Path(sys.argv[2]),int(sys.argv[3]),json.load(sys.stdin))
    check(hits,'not G55')
    print(json.dumps(result))
def child(argv,cwd,home,body=None):
    p=subprocess.run([sys.executable,'-I','-B','-S',str(BASE)]+argv,cwd=cwd,input=body,
        env=dict(HOME=str(home),TMPDIR=str(home),PATH='/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8'),capture_output=True,timeout=240)
    check(p.returncode==0,(argv,p.stderr.decode()[-850:],p.stdout.decode()[:850]))
    return p.stdout
def repeat(pair):
    rel,expected=pair
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        if rel.endswith('cold_replay.py'):
            import fixtures
            counts=[];total=0;seal=None
            for n,docs in enumerate(fixtures.series(),1):
                packet=json.loads(child(['stage',str(base/'graph'),str(n)],base,base,json.dumps(seal).encode()))
                seal=packet['seal']
                check(seal['version']=='G5.5' and packet['values']==fixtures.truth(docs),'new process')
                counts.append(len(packet['executed']));total+=len(packet['values'])
            actual=dict(workers=len(counts),verified=total,executions=counts,stats=packet['stats'])
            check(json.loads((OLD/expected).read_bytes())==actual,'cold')
        else:
            raw=child(['run',rel],(OLD/rel).parent,base)
            check(raw==(OLD/expected).read_bytes(),'old output drift '+rel)
    return rel
def all_tests():
    from concurrent.futures import ThreadPoolExecutor
    registration();validate()
    with ThreadPoolExecutor(max_workers=3) as work:
        results=list(work.map(repeat,TESTS[:-1]))
    registration();validate()
    return dict(entry='G55',stages=8,tests=results,supervision_groups=26,sha256=pin(ROOT/'g55.py'),
                semantic=pin(ROOT/'semantic55.py'),parent_files=verify(OLD)['count'])
if __name__=='__main__':
    if sys.argv[1:2]==['run']:execute(sys.argv[2])
    elif sys.argv[1:2]==['stage']:eachstage()
    else:print(json.dumps(all_tests(),indent=2))
