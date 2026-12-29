"""Read-only reproducibility entry point. Recompute predictions, including negative results."""
import re,os,subprocess,sys
from statistics import median
from cases5 import HERE,PKG,CONF,B,packages
from reference5 import validate,pin
from replay5 import encode, G5
import rollup5,score5,entry5,archive_edits,faults5,local_cost_g5 as cost5
from rollup5 import load

def match(p):
    lines=p.read_text().splitlines()
    checked={}
    for line in lines:
        h,f=line.split('  ',1)
        assert f not in checked and pin(p.parent/f)==h,(p,f)
        checked[f]=h
    return checked
def inventory():
    return {p.relative_to(HERE).as_posix():pin(p) for p in HERE.rglob('*')
            if p.is_file() and '__pycache__' not in p.parts and p.name not in ('SHA256SUMS','.DS_Store')}
def review():
    import json
    from network14 import Network14
    assert G5 is Network14
    n=G5();n.file('source','one');n.file('derived','value','result',groups=[['source']])
    m=Network14.restore(n.checkpoint());m.file('source','two')
    assert not G5.restore(m.checkpoint()).state_of('derived')['current']
    for v in (16,17,18):
        reg=json.loads((HERE.parent/f'登记快照_v{v}.json').read_bytes())
        assert reg['上一登记']==f'登记快照_v{v-1}.json'
        for name,h in reg['核对'].items():assert pin(HERE.parent/name)==h,name
        if v>16:assert reg['版本']=='G5'
    assert len(match(HERE.parent/'G4_rc14_v1/SHA256SUMS'))==105
    assert len(match(HERE.parent/'G5_v1/SHA256SUMS'))==3
    assert len(inventory())==reg['封存条数']
    for f in ['gate','diagnostic','entry']:match(HERE/(f+'.sha256'))
    sources=match(HERE/'sources.sha256')
    paths=archive_edits.paths()+[B/'selection.json']+[p for c in PKG for p in packages(c)]
    assert set(sources)=={os.path.relpath(p,HERE) for p in paths} and len(sources)==186
    for p in list(HERE.glob('*.md'))+[HERE.parent/'版本台账_G5.md',HERE.parent/'G5_v1/版本说明.md']:
        for url in re.findall(r'\]\(([^)\n]+)\)',p.read_text()):
            if not url.startswith(('https://','http://','#')):assert (p.parent/url.split('#')[0]).is_file(),url
    validate()
def price():
    rec=load('cost')
    assert len(rec['raw'])==rec['repeats']==5 and cost5.summarize(rec['raw'])==rec['median']
    for code in PKG+CONF:
        data=load(code)
        for r in rec['raw']:
            for method,v in data['methods'].items():
                for cost,entry in zip(r[code][method],v['timeline'],strict=True):
                    assert cost[3:]==[entry['snapshot_bytes'],len(entry['ran'])]
        x=rec['query'][code]
        assert all(v==median(r[k] for r in x['us']) for k,v in x['median'].items())
        assert x['count']==sum(len(r['changed']) for r in data['methods']['G5']['timeline'][1:])
    assert load('fault_cost')['cpu_ms']>0
    assert all(pair[0]>0 for pair in load('entry_cost').values())
def check():
    assert __debug__
    pre=match(HERE/'SHA256SUMS')
    assert pre==inventory()
    review()
    if '--parents' in sys.argv:
        subprocess.run([sys.executable,'-B','verify14.py'],cwd=HERE.parent/'G4_rc14_v1',check=True)
    for code in PKG+CONF:
        for whole in ([False,True] if code in PKG else [False]):
            trial=score5.trial(code,whole)
            score5.check(trial)
            assert trial==load(code+('_whole' if whole else '')),code
            print('replayed',code,whole,flush=True)
    assert archive_edits.report(CONF)==load('archive')
    assert faults5.report()==load('faults')
    assert entry5.report()[0]==load('entry')
    price()
    assert rollup5.report()==load('summary')
    assert inventory()==pre
    print('G5 verified:',len(pre),'files, 186 archive inputs, 7 projects, 9 panels, 5 methods, costs and supplements')
if __name__=='__main__':check()
