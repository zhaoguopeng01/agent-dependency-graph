import json
from core import Network, digest
from adapt_lvk import Maps
from adapt_air import Airflow,rows,intake

def run():
    q=Maps()
    for i,role,v in [('1','bat','2'),('2','map','3')]:
        q.step(dict(id=i,event='a',role=role,utc=i,map='x.fits',version=v))
    r=q.net.record(('1','routing'))
    assert r['status']=='pending' and '1' in q.tables()['review'] and not q.tables()['current']
    with open('gates/2/finding.json') as f:old=json.load(f)
    assert old['queue']==q.tables(legacy=True) and old['state']==r
    n=Network('example','AB')
    k=('up','time')
    d=('room','schedule')
    n.begin('meeting',1);n.link(k,d);n.commit()
    n.begin('change',2);n.link(k,d,watch=['sources']);n.commit()
    n.begin('interrupted',3);n.link(k,d,watch=['status']);n.abort()
    assert n.links_at(1)[k][d]==('scope','status','value') and n.links_at(2)[k][d]==('sources',)
    assert n.links_at(2)==dict(n.links)
    a=Airflow()
    count=0
    for evt in intake(rows()):
        a.step(evt)
        count+=1
        assert a.net.links_at(count)==dict(a.net.links)
    assert count==96
    # Reconnect from the serialized journal alone. Never use this to infer facts from absent documents.
    journal=[dict(event=t['event'],links=t['links']) for t in a.net.trace]
    loaded=Network('airflow','AB')
    loaded.trace=json.loads(json.dumps(journal))
    assert loaded.links_at(count)==dict(a.net.links)
    return dict(active_links=sum(len(c) for c in a.net.links.values()),prefixes=count,
                controlled=q.tables(),legacy=q.tables(True),link_history=journal)
