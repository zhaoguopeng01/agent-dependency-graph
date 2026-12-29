"""Offline audit. No calls to inference clients. Writes graph scratch only in a temporary directory."""
from pathlib import Path
from hashlib import sha256
import subprocess,sys,json
B=Path(__file__).resolve().parent
P=B.parent
sys.path[:0]=[str(B),str(P)]
import 当前运行入口 as current

def read(path):return json.loads(path.read_bytes())
def check_manifest(root):
    items=set()
    for line in (root/'SHA256SUMS').read_text().splitlines():
        fingerprint,name=line.split('  ',1)
        p=root/name
        assert p.resolve()==p and p.is_relative_to(root) and name not in items and sha256(p.read_bytes()).hexdigest()==fingerprint,name
        items.add(name)
    assert items=={str(x.relative_to(root)) for x in root.rglob('*') if x.is_file() and x!=root/'SHA256SUMS'}
    return len(items)
def call(script,expected=None):
    c=subprocess.run([sys.executable,'-I','-B','-S',str(B/script)],cwd=B,capture_output=True,text=True)
    if c.returncode:
        print(c.stderr[-1400:])
        raise RuntimeError(script)
    if expected:
        assert json.loads(c.stdout)==read(B/'results'/expected),script
    else:
        assert 'Ran 17 tests in ' in c.stderr and c.stderr.rstrip().endswith('OK')
    print('OK',script,flush=True)
def manifest():
    for n in (29,30,31):
        card=read(P/f'登记快照_v{n}.json')
        for file,d in card['核对'].items():
            assert sha256((P/file).read_bytes()).hexdigest()==d,file
        root={29:P/'G5_5_v1',30:P/'G5_5_实际任务验证_v1',31:B}[n]
        count=check_manifest(root)
        assert count==card['封存条数']
        print('sealed',n,count,flush=True)
def run():
    assert sys.flags.no_site and sys.flags.isolated and sys.flags.dont_write_bytecode and __debug__
    if len(sys.argv)==1:manifest()
    else:assert sys.argv[1:]==['--before-seal']
    stamp=current._check()
    assert len(stamp['checked'])==14
    for name in read(B/'cases.json'):
        try: current.check_task(name)
        except ValueError: pass
        else: raise AssertionError('unqualified candidate '+name)
    assert not current.check_task('S240422ed','regression')['comparative']
    call('test_path.py');call('test_admission.py','gate.json');call('legacy.py','legacy.json')
    import replay
    from score_run import score
    # Instead of a private test route, dispatch all six releases via the public default.
    replay.stage=current.stage
    actual=replay.replay(6)
    expected=read(B/'results/six.json')
    for x,z in zip(actual,expected,strict=True):
        assert x==z,(x['stage'],[k for k in z if z[k]!=x[k]])
    assert score(actual)==read(B/'results/audit.json')
    print('OK current.stage T1-T6: exact decisions, evidence, input counts, no new model',flush=True)
    call('capabilities.py','acceptance.json')
    first=B/'first'
    for f in ('two','four'):
        for x,z in zip(read(first/(f+'.json')),read(first/'six.json')):
            assert {k:x[k] for k in x if k!='archive_bytes'}=={k:z[k] for k in z if k!='archive_bytes'}
    for row in (first/'before.sha256').read_text().splitlines():
        h,k=row.split('  ',1)
        path=(B/k if k.endswith('.md') else first/'entry.initial.py.txt' if k=='entry.py'
              else first/(k+'.txt') if k.endswith('.py') else first/k)
        assert sha256(path.read_bytes()).hexdigest()==h,k
    assert sha256((first/'route.py.txt').read_bytes()).digest()==sha256((B/'route.py').read_bytes()).digest()
    if len(sys.argv)==1:manifest()
    print('PASS. Scope: engineering replay, not delivery quality or net cost.')
if __name__=='__main__':run()
