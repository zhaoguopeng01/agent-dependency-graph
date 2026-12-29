"""Fail closed on writes, network and subprocesses. Regenerate scores from frozen answers only."""
import sys,os
def guard(event,args):
    if event in ['socket.connect','socket.getaddrinfo','subprocess.Popen','os.system','os.posix_spawn']:
        raise RuntimeError('offline')
    if event=='open' and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC):raise PermissionError(13,'read-only')
sys.addaudithook(guard)
import io,contextlib,runpy
from out4 import *
import tables4,metrics4,checks4,necessity4,migrate4
def manifest():
    return ''.join(digest(p)+'  '+str(p.relative_to(P))+'\n' for p in sorted(P.rglob('*'))
        if p.is_file() and p!=P/'SHA256SUMS' and p.name!='.DS_Store' and '__pycache__' not in p.parts)
def run(sealed=True):
    assert __debug__
    if sealed:
        assert manifest()==(P/'SHA256SUMS').read_text()
        for f,h in read(P.parent/'登记快照_v5.json')['核对'].items():assert digest(P.parent/f)==h
    assert pins()==read(LOCK)
    with contextlib.redirect_stdout(io.StringIO()):
        for x in BATCH:export(x)
        switch4.masked()
        roles4.masked()
        runpy.run_path(str(P/'legacy/verify.py'),run_name='__main__')
    for f,v in [('metrics',metrics4.audit()),('total',totals()),('grades',grade()),('scope_counts',necessity4.evaluate()),('migration',migrate4.measures())]:
        assert fmt(v)==fmt(read(P/(f+'.json'))),f
    assert not grade()['changed_F']
    t=read(P/'cpu.json')
    for a,v in t['raw'].items():assert t['median_cpu_ms'][a]==metrics4.median(v) and len(v)==15
    assert tables4.report()==(P/'02_逐次结果.md').read_text()
    assert not list(P.rglob('unresolved.json'))
    assert totals()['all']['retries']==0
    for p in P.rglob('*.md'):
        for ref in re.findall(r'\]\(([^)\n]+)\)',p.read_text()):
            if not ref.startswith(('https://','http://','#')):assert (p.parent/ref.split('#')[0]).is_file(),(p,ref)
    print(checks4.checks())
    print('OK',grade()['primary']['sizes'],totals()['all'])
    if sealed:assert manifest()==(P/'SHA256SUMS').read_text()
if __name__=='__main__':run('--pre' not in sys.argv)
