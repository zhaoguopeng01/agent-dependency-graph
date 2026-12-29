"""Offline inspection of the last charged reply when trial stopped before commit."""
from trial import *
def residue(arm,save=False):
    home=RUN/'T2'/arm
    r=g.read(home/'result.json')
    assert r['issue']=='budget' and r['state']is None and r['packet_tokens']is None
    bills=r['bills']
    assert cap(bills[:-1])<128000<cap(bills)
    assert bills[-1]['part']=='reread' and not r['answer'] and not (home/'reader').exists()
    seen=[]
    def replay(name,prompt,schema):
        assert name==bills[len(seen)]['part'] and (home/name/'usage.json').exists()
        reply=call(home/name,prompt,schema,False,seen)
        return json.loads(reply)if schema is not None else reply
    b=g.read(P/'inputs/T2.json')
    prior=g.read(RUN/'T1'/arm/'result.json')['state']
    s=author(b,prior,replay)if arm=='B4'else regular(arm,b,prior,replay)
    assert seen==bills and not s.get('fallback') and not s.get('unknown')
    pkt=s['packet']
    z=json.loads(readout(home/'reread'))
    if arm in ['B4','B3']:
        assert pkt['note']==z['note'] and set(z['selected'])==set(x['id']for x in pkt['docs'])
    info=dict(not_committed=True,parent=sha(home/'result.json'),before=cap(bills[:-1]),after=cap(bills),
        last_part=bills[-1]['part'],read=s['reread'],selected=[x['id']for x in pkt['docs']],
        size=count(dict(note=pkt['note'],docs=pkt['docs'])),packet=pkt)
    stable(P/f'residual_{arm}.json',info,save)
    return s,info
