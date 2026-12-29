"""One fixed batch at a time. No timers or background scheduling."""
from trial import *
from concurrent.futures import ThreadPoolExecutor
import fcntl,contextlib
LOCK=ROOT/'experiment.lock.json'
QC=ROOT/'qc'
def roll(seq,n):
    k=n%len(seq);return list(seq[k:])+list(seq[:k])
def schedule(batch,model):
    codes=[f'S{batch:02d}',f'T{batch:02d}']
    if (batch+(model=='G'))%2==0:codes.reverse()
    deliver=[(code,'I0') for code in codes]
    for t in (1,2,3):
        for code in (codes if t%2 else codes[::-1]):
            offset=2*(batch-1)+int(code[0]=='T')
            seq=roll(sorted(MAIN,key=lambda s:sha('S3-dev-v1|main|'+s)),offset+t-1)
            if t==2:
                extra=roll(sorted(DIAG,key=lambda s:sha('S3-dev-v1|diagnostic|'+s)),offset)
                seq=seq+extra if offset%2 else extra+seq
            deliver.extend((code,a+str(t)) for a in seq)
    assert len(set(deliver))==len(deliver)==36
    for i,(c,k) in enumerate(deliver):
        assert all((c,p) in deliver[:i] for p in previous(k))
    return [[c,k] for c,k in deliver]
def evidence():
    paths=[ROOT/f for f in ['取样约定.md','来源勘误.md','task_rules.md','运行约定.md','selection.json','enrollment.json','bridge.py','office.py','qualify.py','qualify_v2.py','probe.py',
        'calibrate.py','fetch.py','events.py','dist.py','software.py','program.py','material.py','enroll.py','semver.cjs','independent.py','verify_delivery.py','reading.py','trial.py','control.py']]
    paths+=[ROOT/u for u in ['接口修订记录.md','统计复核约定.md','stress.py','stress/protocol.json','stress/qualified.json','analysis-plan.json']]
    paths+=[ROOT.parent/'开发实验_v1'/u for u in ['首批技术中止.md','experiment.lock.json','ui.lock.json','technical-close.json']]
    paths+=[ROOT/u for u in ['guarded.py','handback.py','guard_tests.py','audit_guarded.py','closing_check.py','closing-test/tasks.json','closing-test/lock.json','closing-test/passed.json','并行运行说明.md','lanes.py','补充诊断约定.md']]
    paths+=[ROOT.parent/'开发实验_v2'/u for u in ['experiment.lock.json','ui.lock.json','lanes.lock.json','technical-close.json','首轮运行核查.md']]
    paths+=list((ROOT/'cases').glob('*.json'))+list((ROOT/'assessment').glob('*.json'))
    paths+=[p for p in (ROOT/'qualification').rglob('*.json') if p.name in {'pass.json','lock.json','sizing.json'}]
    paths+=[ROOT.parent/'把关版_v1'/p for p in ['03_实验方案.md','04_验收与防偏.md','review/manifest.sha256']]
    paths+=[API/p for p in ['gpt_api.py','isolated_client.py','.audit/runtime.json','.audit/transport.json']]
    paths+=[ROOT/u['path'] for c in read(ROOT/'selection.json') for u in c['observations']]
    return {str(p.relative_to(ROOT.parent.parent)):sha(p.read_bytes()) for p in paths}
def seal():
    assert not LOCK.exists() and not OUT.exists()
    assert all(read(ROOT/'qualification/v2'/m/'pass.json')['passed'] and read(ROOT/'qualification/sizing'/m/'sizing.json')['visible'] for m in 'QG')
    assert len(read(ROOT/'selection.json'))==12
    old=ROOT.parent/'开发实验_v1'
    assert not (old/'masked').exists()
    prev=ROOT.parent/'开发实验_v2'
    assert not (prev/'masked').exists()
    for q in ['trial.py','trial_r1.py','office.py','bridge.py','independent.py','task_rules.md','reading.py','masked_review.py','verify_delivery.py','derive.py','visibility.py','release.py','统计复核约定.md','analysis-plan.json']:
        assert (prev/q).read_bytes()==(ROOT/q).read_bytes()
    assert all(read(ROOT/'closing-test/passed.json')['results'][m]['passed'] for m in 'QG')
    for t in ['selection.json','enrollment.json','task_rules.md','reading.py','bridge.py','verify_delivery.py','independent.py','masked_review.py','release.py','derive.py','visibility.py','统计复核约定.md']:
        assert (old/t).read_bytes()==(ROOT/t).read_bytes()
    for sub in ['cases','assessment','source']:
        left={p.relative_to(old/sub):sha(p.read_bytes()) for p in (old/sub).rglob('*') if p.is_file()}
        right={p.relative_to(ROOT/sub):sha(p.read_bytes()) for p in (ROOT/sub).rglob('*') if p.is_file()}
        assert left==right
    assert read(old/'experiment.lock.json')['schedule']=={str(j):{m:schedule(j,m) for m in 'QG'} for j in range(1,7)}
    import ast
    def constants(f):
        return [ast.dump(t) for t in ast.parse(f.read_text()).body if isinstance(t,ast.Assign)]
    assert constants(old/'trial_r1.py')==constants(ROOT/'trial_r1.py')
    assert all(read(ROOT/'stress/qualified.json')['results'][m]['passed'] for m in 'QG')
    import independent,verify_delivery
    assert independent.validate()==read(ROOT/'assessment/replication.json')
    verify_delivery.selftest()
    put(LOCK,dict(utc=utc(),files=evidence(),schedule={str(j):{m:schedule(j,m) for m in 'QG'} for j in range(1,7)}))
    print('sealed',sha(LOCK.read_bytes()))
def verify():
    if not __debug__:raise RuntimeError('assertions required')
    q=read(LOCK)
    assert q['files']==evidence()
    assert all(schedule(j,m)==q['schedule'][str(j)][m] for j in range(1,7) for m in 'QG')
    return q
@contextlib.contextmanager
def mutex(m):
    QC.mkdir(exist_ok=True)
    with (QC/f'{m}.guard').open('a') as f:
        fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
def work(n,m,stage):
    with mutex(m):
        seq=verify()['schedule'][str(n)][m]
        assert stage in ['baseline','deliver','first','review']
        if n>1:
            check=read(QC/str(n-1)/'release.json')
            assert check['next']==n and check['lock']==sha(LOCK.read_bytes())
        if stage=='review':
            from reading import rate
            return rate(n,m)
        if stage=='baseline':seq=seq[:2]
        if stage=='first':seq=seq[:10]
        if stage!='baseline':assert (QC/str(n)/'initial.json').exists()
        for c,k in seq:
            data=session(m,c,k)
            if data['pages_sent']!=data['start']['pages']:raise RuntimeError('incomplete automatic material feed')
            if data['cost']['invalid']>=2:raise RuntimeError('inspect malformed outputs')
        print('FINISHED',n,m,stage,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='seal':seal()
    elif sys.argv[1]=='verify':print('valid',len(verify()['files']))
    else:
        stage=sys.argv[1];n=int(sys.argv[2])
        with ThreadPoolExecutor(2) as pool:list(pool.map(lambda m:work(n,m,stage),sys.argv[3] if len(sys.argv)>3 else 'QG'))
