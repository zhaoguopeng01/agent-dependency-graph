"""Offline verification. Does not mutate the parent, start a model, or run a benchmark."""
import sys,subprocess,re
from statistics import median
from g51 import HERE51,PARENT,fmt,fp
import check51,cohort51,text51,measure51,json
from reference5 import pin

ROOT=HERE51.parent
STUDY=ROOT/'G5_任务与接入调研_v1'
def load(p):
    return json.loads(p.read_bytes())
def check_manifest(base,name='SHA256SUMS',closed=False):
    pairs=[v.split('  ',1) for v in (base/name).read_text().splitlines()]
    seen=set()
    for h,f in pairs:
        assert f not in seen and pin(base/f)==h,f
        seen.add(f)
    if closed:assert seen=={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()
        and p.name not in ('SHA256SUMS','.DS_Store') and '__pycache__' not in p.parts}
    return len(pairs)
def script(path,name):
    subprocess.run([sys.executable,'-B',name],cwd=path,check=True)
def inventory():
    for n in (18,19,20):
        v=load(ROOT/f'登记快照_v{n}.json')
        assert v['上一登记']==f'登记快照_v{n-1}.json'
        for k,d in v['核对'].items():assert pin(ROOT/k)==d,k
        root={18:PARENT,19:HERE51,20:STUDY}[n]
        assert check_manifest(root,closed=True)==v['封存条数']
    check_manifest(HERE51,'plan.sha256')
    assert check_manifest(PARENT,'sources.sha256')==186
    for page in [*HERE51.glob('*.md'),*STUDY.glob('*.md'),ROOT/'版本台账_G5.1.md']:
        for ref in re.findall(r'\]\(([^)\n]+)\)',page.read_text()):
            if not ref.startswith(('https://','http://','#')):assert (page.parent/ref.split('#')[0]).is_file(),ref
    official=load(STUDY/'codex_check.json')
    assert len(official)==6 and all(all(r['loc'].values()) for r in official.values())

def prices():
    cost=load(HERE51/'timing.json')
    assert len(cost['raw'])==6 and measure51.summarize(cost['raw'])==cost['summary']
    for rep in cost['raw']:
        for k in cohort51.PKG+cohort51.CONF:
            assert len({tuple(x['digest'] for x in rep[k][m]) for m in measure51.MODES})==1
            for method in measure51.MODES:
                assert sum(t['runs'] for t in rep[k][method])==load(HERE51/'cohort.json')['rows'][k][method]['counts']['executions']
    aux=load(HERE51/'trail_cost.json')
    assert all(median(r[k][0] for r in aux['time'])==x for k,x in aux['median_cpu'].items())
def verify():
    assert __debug__
    inventory()
    if '--parents' in sys.argv:script(PARENT,'verify5.py')
    script(HERE51,'inherit51.py')
    script(HERE51,'test51.py')
    script(STUDY,'task_verify.py')
    print('checking intake and documents',flush=True)
    r=check51.report()
    assert r==load(HERE51/'intake.json')
    assert r['stats']['misrecorded/now']['rejected']==18 and r['stats']['correct/now']['accepted']==18
    assert r['stats']['misrecorded/next']['prior_wrong']==4 and all(x['match'] and x['journal_match'] for x in r['rows'])
    t=text51.report()
    assert t==load(HERE51/'documents_final.json')
    assert t['totals']['due']==t['totals']['hit']==18 and not t['errors']
    print('checking full cohort',flush=True)
    c=cohort51.report()
    assert c==load(HERE51/'cohort.json')
    assert all(x['periods_ok']==33 and x['due']==71 and x['stable']==244 and x['extra']==27 for x in c['summary'].values())
    prices()
    inventory()
    print('Verified G5.1, both manifests, source receipts, 7 projects, 6 timing rounds, 18 fault windows and 29 archive writes')
if __name__=='__main__':verify()
