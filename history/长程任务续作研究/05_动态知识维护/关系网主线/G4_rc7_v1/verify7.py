"""Read-only local replay. No new completions, edits to labels or timing reruns."""
from tables7 import *
import audit7,packing7,counter7
def manifest():
    return ''.join(digest(p)+'  '+str(p.relative_to(H))+'\n' for p in sorted(H.rglob('*')) if p.is_file() and p.name not in ('.DS_Store','SHA256SUMS') and '__pycache__' not in p.parts)
def check_seal():
    assert manifest()==(H/'SHA256SUMS').read_text()
    for f,h in read(H.parent/'登记快照_v8.json')['核对'].items():assert digest(H.parent/f)==h,f
def main(sealed=True):
    if not __debug__:raise RuntimeError('asserts required')
    if sealed:check_seal()
    subprocess.run([sys.executable,'-B','verify6.py'],cwd=V6,check=True,stdout=subprocess.DEVNULL)
    assert same(read(GATE),gate())
    assert not read(H/'scores.json')['tests']['new_risk']
    assert all(read(H/'r1.scores.json')['tests'].values())
    for name,fn in [('audit',audit7.audit),('budget',combine),('evidence',evidence_audit),
             ('packing',packing7.compute),('counter',counter7.check)]:
        assert same(read(H/(name+'.json')),fn()),name
    for filename,content in build_tables().items():assert (H/filename).read_text()==content
    tim=read(H/'timing.json')
    for a,l in tim['raw'].items():
        assert len(l)==15 and min(l)>0 and round(statistics.median(l),4)==tim['median'][a]
    assert tim['journals']['G']==sum(read(PIN)['positions'][str(k)]['size'] for k in TRIALS)
    assert tim['journals']['G6']==read(V6/'timing.json')['journals']['G6']
    assert all(x['fit'] for x in read(H/'packing.json').values())
    assert sum(x['roundtrip'] for x in read(H/'packing.json').values())==53
    assert not any(read(H/'counter.json')[f] for f in ['position_diff','pair_diff'])
    assert len(read(H/'audit.json')['r1']['rows'])==127
    refs=0
    for f in H.rglob('*.md'):
        for uri in re.findall(r'\]\(([^)\n]+)\)',f.read_text()):
            if not uri.startswith(('https://','http://','#')):
                assert (f.parent/uri.split('#')[0]).exists(),(f.name,uri)
                refs+=1
    if sealed:check_seal()
    print('OK G4-rc7 + r1',len(manifest().splitlines()),'files,',refs,'local links, 56 checks, 134 positions, 127 pairs, 13 fresh receipts,',read(H/'budget.json')['new']['count'],'tokens')
if __name__=='__main__':main('--pre' not in sys.argv)
