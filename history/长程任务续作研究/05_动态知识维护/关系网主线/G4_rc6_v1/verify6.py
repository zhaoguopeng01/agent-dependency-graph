"""Read-only verification. Never create completions or relabel the work."""
from budget6 import *
from impact6 import evaluate
from contrast6 import contrast
from provenance6 import binding
from pairscore6 import tally
from tables6 import tables,pair_table
def manifest():
    return ''.join(digest(p)+'  '+str(p.relative_to(ROOT))+'\n' for p in sorted(ROOT.rglob('*')) if p.is_file() and p.name not in ('.DS_Store','SHA256SUMS') and '__pycache__' not in p.parts)
def main(sealed):
    if sealed:
        assert manifest()==(ROOT/'SHA256SUMS').read_text()
        for p,v in read(ROOT.parent/'登记快照_v7.json')['核对'].items():assert digest(ROOT.parent/p)==v
    assert same(read(GATE),gate())
    for f,fn in [('budget.json',lambda:combine(3)),('binding.json',binding),('contrast.json',contrast),('semantic/impact.json',evaluate),('pair_check/result.json',tally)]:
        assert same(read(ROOT/f),fn()),f
    assert tables()==(ROOT/'02_逐项核查.md').read_text()
    assert pair_table()==(ROOT/'03_关系判读.md').read_text()
    cpu=read(ROOT/'timing.json')
    assert all(len(vals)==15 and all(y>0 for y in vals) and statistics.median(vals)==cpu['median'][key] for key,vals in cpu['raw'].items())
    assert sum(read(LOCK)['positions'][str(k)]['bytes'] for k in TRIALS)==cpu['journals']['G6']
    logs=[]
    for k in TRIALS:
        d,n=prior(k);start=len(n.trace);fields5.compute(d['input'],act5.decode(d),net=n,space='delivery')
        logs.append(len(fmt(n.trace[start:]).encode()))
    assert sum(logs)==cpu['journals']['R5']
    uses=[read(p) for p in ROOT.rglob('usage.json')]
    assert len(uses)==len({u['thread'] for u in uses})==10
    total=sum(u['input']+u['output'] for u in uses)
    assert total==read(ROOT/'budget.json')['spent']['count']+read(ROOT/'semantic/impact.json')['cost']['count']
    assert not list(ROOT.rglob('unresolved.json'))
    links=0
    for f in ROOT.rglob('*.md'):
        for uri in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if not uri.startswith(('https://','http://','#')):
                assert (f.parent/uri.split('#')[0]).exists(),(f.name,uri)
                links+=1
    if sealed:assert manifest()==(ROOT/'SHA256SUMS').read_text()
    print('OK',len(uses),total,links,'local links; branch locks, references, predicates, action receipts, pair checks, scores and costs')
if __name__=='__main__':main('--pre' not in sys.argv)
