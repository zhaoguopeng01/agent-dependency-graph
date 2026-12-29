"""One-command read-only verification. No access to live model services."""
import sys,os
def offline(event,args):
    if event in ('socket.connect','socket.getaddrinfo','subprocess.Popen','os.system','os.posix_spawn'):
        raise RuntimeError('offline')
    if event=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):
        raise PermissionError(13,'read-only')
sys.addaudithook(offline)
from blind import *
import io,contextlib,runpy,account,bounded,fork,adjudicate,current,repair,guard_test,scope

def manifest():
    return ''.join(digest(f)+'  '+str(f.relative_to(ROOT))+'\n' for f in sorted(ROOT.rglob('*'))
        if f.is_file() and f!=ROOT/'SHA256SUMS' and f.name!='.DS_Store' and '__pycache__' not in f.parts)
def verify(sealed=True):
    if sealed:
        assert manifest()==(ROOT/'SHA256SUMS').read_text()
        entry=read(G/'登记快照_v4.json')
        for k,h in entry['核对'].items():assert digest(G/k)==h,k
    assert fmt(locked())+'\n'==LOCK.read_text()
    assert fmt(baseline())==fmt(read(ROOT/'baseline/rc2.json'))
    for name,data in zip(['r1','packet'],scope.check()):
        assert fmt(data)==fmt(read(ROOT/f'baseline/{name}.json'))
    print(guard_test.diagnostic())
    argv=sys.argv
    for f in (ROOT/'cases').glob('*.py'):
        sys.argv=[str(f)]
        runpy.run_path(str(f),run_name='__main__')
    sys.argv=argv
    for line in (ROOT/'supplement/SHA256SUMS').read_text().splitlines():
        h,f=line.split('  ',1);assert digest(ROOT/'supplement'/f)==h
    sys.path.insert(0,str(ROOT/'supplement'))
    runpy.run_path(str(ROOT/'supplement/audit.py'),run_name='__main__')
    assert repair.pins()==read(repair.ROOT2/'lock.json')
    with contextlib.redirect_stdout(io.StringIO()):
        for k in range(1,16):
            if gate(k).with_name('stop.json').exists():continue
            assert read(gate(k))==check(k)
        for name,ks in [('first',[1,2,3]),('second',[4,5,6]),('parent',[10,11,12,13]),('remaining',[14,15])]:
            account.overflow.blind_maven(name,ks)
        bounded.review()
        fork.review()
        rc=ROOT/'review';di=read(rc/'repair-blind.json');mapping=read(rc/'repair-mapping.json')
        pairs=[]
        for k in range(1,7):
            d=repair.diagnose(k,False);r=read(spot(k,'G')/'receipt.json')
            for fp,a in d['unique'].items():
                code=sha(fp+'|'+str(k)+'|masked')[:10]
                assert mapping[code]==[k,[z for z in ('P','L') if d['hashes'][z]==fp]]
                assert di[code]==dict(任务=r['id'],期次=r['t'],可见委托原件及本组上期稿=r['visible'],实际提交=a['writer'])
                pairs.append(code)
        assert sorted(pairs)==sorted(di)
        costs,notes=account.main()
    assert costs==read(ROOT/'usage_totals.json') and notes==read(ROOT/'candidates.json')
    assert fmt(adjudicate.scores())==fmt(read(ROOT/'outcomes.json'))
    assert current.capture(range(1,16))==read(ROOT/'current.json')
    import audit_metrics
    assert audit_metrics.metrics()==read(ROOT/'metrics.json')
    assert runpy.run_path(str(ROOT/'preflight.py'))['confirm'](ROOT/'preflight15')==read(ROOT/'preflight15.json')
    for n in ('F/use','G/maintain'):
        assert digest(ROOT/'preflight15'/n/'request.json')==digest(gate(15).parent/n/'request.json')
    assert runpy.run_path(str(ROOT/'tables.py'))['make_table']()==(ROOT/'02_逐次结果.md').read_text()
    for f in ROOT.rglob('*.md'):
        prose=re.sub(r'(`+)[^\n]*?\1','CODE',f.read_text())
        for link in re.findall(r'\]\(([^)\n]+)\)',prose):
            if not link.startswith(('http://','https://','#')):assert (f.parent/link.split('#')[0]).exists(),(f,link)
    if sealed:assert manifest()==(ROOT/'SHA256SUMS').read_text()
    print('offline receipts, forward states, blinded files, adjudication and current references OK',costs['threads'],costs['total_tokens'])
if __name__=='__main__':verify('--pre' not in sys.argv)
