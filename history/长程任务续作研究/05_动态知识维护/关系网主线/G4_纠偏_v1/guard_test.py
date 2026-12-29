"""Offline counterexamples only, not observations in live scoring."""
from claims import *
def diagnostic():
    c={'id':'controlled','rule':'do work','initial':'',
       'steps':[{'at':'one','task':'A','docs':[{'id':'x','text':'approved only for 1'}]},
                {'at':'two','task':'B','docs':[{'id':'y','text':'superseded'}]}]}
    x=make(c,1,'');y=make(c,2,'work')
    def item(name,source,q,state='本期适用'):
        return dict(key=name,scope='1',claim=q,state=state,evidence=[dict(source=source,quote=q)])
    a=item('k','x','only for 1')
    n=Maintainer('Q')
    p,m=n.apply(x,dict(items=[a,item('key2','x','x'),item('future','y','superseded'),item('both','x','approved'),item('both','x','approved'),item('u','x','approved')]),1)
    assert len(m['reject'])==4 and len(p['本期候选'])==2
    assert n.n.read_for(('condition','k'),'1') is None
    n.save(dict(body='work',source_ids=['x']),1)
    p,m=n.apply(y,dict(items=[item('k','y','superseded','已驳回')]),2)
    assert p['上稿共用来源且本次应复查的事项']==['k','u']
    assert n.n.record(('condition','k'))['status']=='revoked' and n.n.get(('condition','k'))==None
    assert n.n.record(('condition','u'))['scope']=='历史未复核'
    assert n.n.at(('condition','k'),1)['value']['仅指此条件']=='only for 1'
    assert len(p['本期候选'])==1
    assert n.n.links_at(len(n.n.trace))==dict(n.n.links)
    return 'future, missing quote, duplicate, scope, omission, retract, review trigger, audit OK'
if __name__=='__main__':print(diagnostic())
