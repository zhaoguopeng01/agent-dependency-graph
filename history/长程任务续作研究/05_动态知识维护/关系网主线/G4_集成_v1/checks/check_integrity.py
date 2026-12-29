"""Tests on explicit relations only. No implicit edge discovery or text interpretation."""
from copy import deepcopy
import json
from core import Network,digest
from adapt_rules import Conditions
from adapt_lvk import Maps


def aliases():
    from checks.check_compat import e
    import check as frozen
    data=frozen.snapshots()
    archive={x['id']:x for _,b,_,_ in data for x in b['raw']+b['docs']}
    index=frozen.Index.from_verified(data)
    r=frozen.diagnostics(index,archive)
    assert r==e.g.read(frozen.R/'qualification.json')['checks']
    assert r['pairs']==dict(tp=104,tn=26628,fp=0,fn=0)
    return r


def run():
    cases={}
    g=Network('controlled','AB')
    x=('item','number')
    main=('paper','body')
    citation=('paper','footnote')
    review=('notice','permit')
    g.begin('source1',1)
    g.link(x,main,watch=['value','status'])
    g.link(x,citation,watch=['sources'])
    g.link(x,review,watch=['scope','status'])
    g.put(x,85,['doc1'],scope='all')
    assert g.children(x)==[main,citation,review]
    g.commit()
    g.begin('same-value',2)
    g.put(x,85,['doc2'],scope='all')
    assert g.children(x)==[citation]
    cases['replace_source_only']=g.commit()
    g.begin('narrow',3)
    g.put(x,85,['doc2'],scope='restricted')
    assert g.children(x)==[review] and g.read_for(x,'all') is None
    cases['same_value_new_scope']=g.commit()
    g.begin('repeated',4)
    g.put(x,85,['doc2'],scope='restricted')
    assert not g.children(x) and not g.commit()
    cases['repeat']=True
    g.begin('expired',5)
    g.put(x,None,['revoked'])
    assert set(g.children(x))=={main,citation,review} and not g.get(x)
    cases['withdraw']=g.commit()
    g.begin('restore',6)
    g.put(x,85,['doc3'],scope='restricted')
    assert set(g.children(x))=={main,citation,review}
    cases['restore']=g.commit()
    assert g.at(x,5)['status']=='revoked' and g.at(x,1)['sources']==['doc1']

    # No same-name aliasing or temporal backfill when resolving references.
    g.begin('referrer',7)
    g.arrive('item','7')
    for name in ('8a','8b'):g.cite('item','7',name)
    g.arrive('other','8a')
    assert len(g.waiting)==2
    g.commit()
    old=digest(g.trace)
    g.begin('partial',8)
    g.arrive('item','8a')
    g.put(x,None,['corrupt'])
    g.link(x,main,watch=['sources'])
    g.abort()
    assert len(g.waiting)==2 and g.get(x)==85 and digest(g.trace)==old
    g.begin('revision',8)
    g.arrive('item','8a')
    g.put(x,87,['8a'],scope='restricted')
    assert len(g.waiting)==1 and ('item','7','8b') in g.waiting
    assert g.children(x)==[main,citation]
    g.commit()
    assert digest(g.trace[:-1])==old and g.at(x,7)['value']==85
    cases['interrupted_partial_arrival']=g.trace[-1]

    # A visible new ban is absent from the previous proof set. Its term expires without new text.
    m=Conditions('time')
    fact=dict(id='a',kind='fact',target='x',rev=1,value=85)
    ban=dict(id='new',kind='ban',target='*',rev=1,hi=2)
    actions=[m.advance(dict(put=rows,ask=['x']))[0]['x']['action'] for rows in ([fact],[ban],[])]
    assert actions==['GO','HOLD','GO']
    cases['unlinked_ban_and_expiry']=actions
    # Same file name, different objects or versions must not make a measurement reusable.
    maps=Maps()
    def push(i,role,obj,version):
        maps.step(dict(id=str(i),event=obj,role=role,utc=str(i),map='x.fits',version=version))
    push(1,'bat','a','2')
    push(2,'map','b','2')
    assert '1' in maps.tables()['review']
    push(3,'map','a','3')
    assert '1' not in maps.tables()['current'] and maps.tables()['review']['1']['version_alert']
    assert maps.tables(legacy=True)['current']['1']['version_alert']
    assert maps.net.read_for(('1','routing'),'filename-clue') is None
    push(4,'map','a','2')
    assert not maps.tables()['current']['1']['version_alert']
    push(5,'withdraw','a',None)
    assert '1' in maps.tables()['review']
    cases['different_object_and_map_version']=True
    print('controlled',list(cases))
    return cases
