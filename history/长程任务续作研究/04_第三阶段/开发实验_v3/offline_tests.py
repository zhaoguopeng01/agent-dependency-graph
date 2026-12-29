"""Unit tests for analysis code, synthetic values only. Absolutely no execution trace inputs."""
from masked_review import verdict
from derive import estimates,pair,tally,agreement
from visibility import test_rules
from collections import Counter
from itertools import product
def independent_ci(vals):
    n=len(vals)
    values=sorted(sum(b) for b in product(vals,repeat=n))
    q=lambda k:values[(k*len(values)-1)//40]/(3*n)
    return [q(1),q(39)]
def test():
    for vals in [(-1,1),(-3,2,1,0),(-3,-1,1,0,1),(-1,2,3,-3,1,1),(0,)]:
        assert estimates(vals)['interval']==independent_ci(vals)
    assert estimates((3,)*12)['flip']==2/4096
    assert estimates((0,)*12)['interval']==[0,0]
    assert estimates((-3,)*12)['mean']==-1
    def make(t):
        return [dict(code='S01' if j<3 else 'T02',i=1+j%3,status='done',cost=dict(invalid=0),verdict=dict(delivered=y),first=[bool(y),True],first_text=[True,True]) for j,y in enumerate(t)]
    a=make([True,False,False,True,True,True]);b=make([True,True,False,True,False,False])
    p=pair(a,b)
    assert (p['n'],p['losses'],p['wins'],p['both'],p['neither'],p['projects'])==(6,1,2,2,1,[1,0,1])
    assert p['domains']=={'S':-1,'T':2}
    assert p['bounds']==[1/6,1/6]
    assert agreement(a)['first']['matrix']==[4,0,2,0]
    assert agreement(a)['first_text']['kappa']==None
    x=make([True,False,False,True,None,True])
    assert pair(x,b)['bounds']==[0,1/6] and pair(b,x)['bounds']==[-1/6,0]
    assert tally(x)==dict(n=6,ok=3,failed=2,unknown=1)
    d=dict(short='abcdef',doc='aabbccdd',review=[],discrepancies=[],other=[],wrong={},extra=[],incorrect=[],fail=[],status='done')
    assert verdict(d,{})['delivered']
    assert not verdict(dict(d,wrong={'k':1},fail=['miss']),{})['delivered']
    assert not verdict(dict(d,incorrect=['x']),{})['delivered']
    assert not verdict(dict(d,status='stalled'),{})['delivered']
    for field in ['review','discrepancies','other']:
        try:verdict(dict(d,**{field:['test']}),{})
        except AssertionError:continue
        raise AssertionError('missing adjudication gate')
    assert verdict(dict(d,review=['alias'],wrong={'k':1}),{'file':{'abcdef':{'why':'equivalent', 'bad':[],'outcome':'ok'}}})['delivered']
    assert verdict(dict(d,discrepancies=['x']),{'text':{'aabbccdd':{'why':'unresolved', 'bad':[],'outcome':'open'}}})['delivered'] is None
    print('valid verdicts, ambiguous cases, histories, and exact project distributions OK')
if __name__=='__main__':test();test_rules()
