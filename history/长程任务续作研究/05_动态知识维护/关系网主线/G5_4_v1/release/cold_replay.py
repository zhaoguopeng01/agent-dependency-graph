"""Rebuild the same graph with one fresh interpreter per stage. No persistent workers."""
import json,sys,subprocess,tempfile,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source_check import prior,check,verify,pin,ROOT
import fixtures

def stage(run_root,n,token):
    # Process launched without user packages, credentials or cached imports.
    def local_only(event,args):
        if event.startswith(('socket.','subprocess.','os.exec','os.spawn','os.posix_spawn','os.system')):raise RuntimeError('nonlocal action')
    sys.addaudithook(local_only)
    sys.path.insert(0,str(ROOT))
    from g54 import G54
    g=G54(run_root) if n==1 else G54.resume(run_root,token)
    try:
        docs=list(fixtures.series())[n-1]
        g.publish(n,docs,'Execute the current approved release, order '+str(n))
        jobs=fixtures.jobs()
        result=g.run(jobs)
        stats=g.stats()
        outputs={p:g.read(p) for p in jobs}
        check(all(g.inspect(p)['receipt']['current_check'] for p in jobs),'unchecked approval')
        seal=g.end_stage()
        return dict(seal=seal,executed=result['executed'],changes=result['changed'],values=outputs,stats=stats)
    finally:g.close()

def drive():
    verify(HERE,'acceptance.sha256')
    prior()
    sealed=None;counts=[];num=0
    with tempfile.TemporaryDirectory(prefix='g54cross_') as tmp:
        base=Path(tmp).resolve()
        for n,docs in enumerate(fixtures.series(),1):
            proc=subprocess.run([sys.executable,'-I','-B','-S',str(Path(__file__).resolve()),'step',str(base/'graph'),str(n)],
                    input=json.dumps(sealed),text=True,capture_output=True,
                    env={'HOME':str(base),'TMPDIR':str(base),'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin:/usr/sbin:/sbin'},timeout=80)
            check(proc.returncode==0,proc.stderr[-1300:])
            packet=json.loads(proc.stdout)
            check(packet['values']==fixtures.truth(docs),'new-process output drift')
            sealed=packet['seal']
            counts.append(len(packet['executed']))
            num+=len(packet['values'])
        check(counts==[13,0,1,4,4,3,4,4],counts)
        return dict(workers=len(counts),verified=num,executions=counts,stats=packet['stats'])
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='step':
        print(json.dumps(stage(Path(sys.argv[2]),int(sys.argv[3]),json.load(sys.stdin))))
    else:print(json.dumps(drive(),indent=2,sort_keys=True))
