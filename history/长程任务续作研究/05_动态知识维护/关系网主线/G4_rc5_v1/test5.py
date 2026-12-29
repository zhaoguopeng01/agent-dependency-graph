from directed5 import *
from itertools import product
def cases():
    n=Network('unit','AB')
    def src(z,s='source'):return (z,[s])
    formula={'C':[['A','B'],['D']],'use':[['C','scope']],'independent':[['B']]}
    facts={x:src('off') for x in 'ABD'};facts['scope']=src('on')
    z=Branches(n,'test',facts,formula)
    t=0
    for a,b,d,q in product(sorted(STATES),repeat=4):
        vals=dict(zip(['A','B','D','scope'],(a,b,d,q)))
        patch={k:src(s) for k,s in vals.items() if facts[k][0]!=s}
        facts.update(patch)
        z.apply(patch)
        assert all(z.value(k)==v for k,v in scan(facts,formula).items())
        if set(vals.values())<={'on','off'}:
            assert (z.value('use')=='on')==(((a==b=='on') or d=='on') and q=='on')
        assert q!='outside' or z.value('use')=='outside'
        t+=1
    z.apply({k:src('on') for k in facts});at=len(z.ends)-1
    assert 'use' not in z.apply({'A':src('off')}) and z.value('C')=='on'
    assert 'use' in z.apply({'D':src('off')}) and z.value('C')=='off'
    assert z.value('independent')=='on'
    assert z.apply({'A':src('off','new')})==[] and z.trace('C',-1)['A'][1]==['new']
    assert z.trace('C',at)['A'][1]==['source']
    assert z.apply({'A':src('off','new')})==[]
    z.apply({'A':src('unknown')});assert z.value('C')=='unknown'
    z.apply({'A':src('conflict')});assert z.value('C')=='conflict'
    z.apply({'A':src('on')});assert z.value('C')=='on'
    before=len(n.trace)
    for fn in [lambda:z.apply({'A':('on',[])}),lambda:z.apply({'B':src('bad')}),
               lambda:Branches(n,'bad',{},dict(a=[['b']],b=[['a']])),
               lambda:Branches(n,'bad',{},dict(a=[['b']])),
               lambda:Branches(n,'test',facts,formula)]:
        try:fn()
        except ValueError:pass
        else:raise AssertionError('invalid accepted')
        assert len(n.trace)==before and not n._open
    assert n.links_at(len(n.trace))==dict(n.links)
    assert all(n.get(k) is None for k in n.fields)
    return dict(states=t,boolean=16,autogrants=0,invalid=5)
if __name__=='__main__':print(cases())
