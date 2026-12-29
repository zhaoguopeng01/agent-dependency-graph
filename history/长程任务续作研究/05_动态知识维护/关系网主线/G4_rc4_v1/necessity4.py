from revision4 import frozen
from base4 import *
from collections import Counter
def evaluate():
    q=read(P/'r1.lock.json')
    assert q==frozen()
    assert digest(P/'tail/labels.json')=='a841e426dbd3a6e8abc87dc1ce1c2cc2a5de237e5c6795b4b1cb6ef6152de39c'
    out={}
    for scope,indices in [('legacy',[2,3,8,11,12]),('tail',[9,13])]:
        labels=read(P/scope/'labels.json')
        table={(x['k'],x['key']):x['label'] for x in labels}
        pred=q['predictions']
        assert len(table)==len(labels)
        assert set(table)=={(k,name) for k in indices for name in pred[str(k)]['keys']}
        assert not set(table.values())-{'应复查','不确定','脱离本期','稳定可沿用'}
        must={i for i,z in table.items() if z=='应复查'}
        uncertain={i for i,z in table.items() if z=='不确定'}
        d=dict(n=len(labels),counts=dict(Counter(table.values())),required=len(must),cautious=len(must|uncertain))
        for a in ['S','G','S1','G1']:
            selected={(k,z) for k in indices for z in pred[str(k)][a]}
            d[a]=dict(recheck=len(selected),covered=len(must&selected),cautious=len((must|uncertain)&selected),
               extra=len(selected-(must|uncertain)),missing=[list(i) for i in sorted(must-selected)],
               unknown=[list(i) for i in sorted(uncertain-selected)])
        out[scope]=d
    return out
if __name__=='__main__':
    m=evaluate()
    print(fmt(m))
    if '--save' in sys.argv:put(P/'scope_counts.json',m)
