"""Run a single batch with precommitted methods, interim replay and explicit QC holds. No background recurrence."""
from control import *
from guarded import session as continued
from audit_guarded import replay,qc
from reading import create_set,rate
from audit_readers import readcheck
from recovery import selftest
from probe import rates
REV=ROOT/'ui.lock.json'
def lockrevision():
    paths=['guarded.py','handback.py','audit_guarded.py','closing_check.py','closing-test/tasks.json','closing-test/lock.json','closing-test/passed.json','trial_r1.py','recovery.py','dispatch.py','audit_r1.py','audit_readers.py','接口修订记录.md']
    return dict(original=sha(LOCK.read_bytes()),files={name:sha((ROOT/name).read_bytes()) for name in paths})
def verify2():
    lk=verify()
    assert read(REV)['revision']==lockrevision()
    assert all(sha((ROOT/n).read_bytes())==v for n,v in read(ROOT/'analysis-plan.json')['scripts'].items())
    assert read(ROOT/'stress'/'qualified.json')['lock']==sha((ROOT/'stress'/'protocol.json').read_bytes())
    assert read(ROOT/'closing-test/passed.json')['lock']==sha((ROOT/'closing-test/lock.json').read_bytes())
    return lk
def parallel(fn,models='QG'):
    with ThreadPoolExecutor(2) as pool:list(pool.map(fn,models))
def gate(n,m,c,k,z):
    reason=''
    if z['status']!='done' or z['cost']['invalid']>=2 or z['start']['pages']!=z['pages_sent']:reason='review'
    if reason:
        a=replay(m,c,k);sig=a['sha256']
        q=QC/str(n)/'exceptions'/f'{m}_{c}_{k}.json'
        if not q.exists() or read(q)['sha256']!=sig:
            raise RuntimeError('checkpoint held for inspection '+str(q))
def run(n,stage,models):
    assert n in range(1,7) and stage in ['baseline','first','deliver','evaluate','all']
    lk=verify2()
    if n>1:
        last=read(QC/str(n-1)/'release.json')
        assert last['lock']==sha(LOCK.read_bytes()) and last['next']==n
    for m in models:identity(m)
    if 'G' in models:
        print('preflight subscription usage',rates(),flush=True)
    def unit(m,full):
        with mutex(m):
            seq=lk['schedule'][str(n)][m]
            for code,k in seq[:full]:
                folder=pathfor(m,code,k)
                if (folder/'final.json').exists():z=read(folder/'final.json')
                else:
                    assert (ROOT/'stress'/'qualified.json').is_file()
                    z=continued(m,code,k)
                gate(n,m,code,k,z)
    def ratem(m):
        with mutex(m):rate(n,m)
    if stage in ('baseline','all'):
        parallel(lambda m:unit(m,2),models);qc(n,'initial')
    assert (QC/str(n)/'initial.json').exists()
    if stage in ('first','deliver','all'):
        parallel(lambda m:unit(m,10),models);qc(n,'first')
    if stage in ('deliver','all'):
        parallel(lambda m:unit(m,36),models);qc(n,'post')
    if stage in ('all','evaluate'):
        assert (QC/str(n)/'post.json').exists()
        create_set(n);parallel(ratem,models);readcheck(n)
    print('FINISHED',n,stage,utc(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='seal':
        verify();selftest()
        assert not [p for p in OUT.glob('*/*/*/state.json') if p.parent.name!='I0']
        put(REV,dict(revision=lockrevision(),utc=utc()))
        print('recovery lock',sha(REV.read_bytes()))
    elif sys.argv[1]=='verify':verify2();print('ok')
    else:run(int(sys.argv[2]),sys.argv[1],sys.argv[3] if len(sys.argv)>3 else 'QG')
