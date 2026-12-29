"""Apply the LVK map changes to existing Swift/BAT reports on the G4-A state."""
import sys
from pathlib import Path
from adapt_e import Desk
from core import Network

OLD=Path(__file__).resolve().parents[2]/'F_下游选择性更新_v1'
sys.path.insert(0,str(OLD/'gw/v2'))
import mechanism as old
sys.path.pop(0)


class Maps:
    def __init__(self,shared=False):
        self.net=Network('LVK','AB')
        self.desk=Desk() if shared else None
        if shared:self.desk.net['gw']=self.net
        self.observed=[]
        self.events=[]

    def ingest(self,doc):
        if self.desk:self.desk.receive(doc)
        for row in old.get_events([doc]):
            self.events.append(row)
            yield row,self.step(row)

    def step(self,row):
        n=self.net
        i,obj=row['id'],row['event']
        n.begin('maps/'+i,row['utc'])
        map_key=(obj,'official-map')
        examine=[]
        if row['role']=='bat':
            if n.record((i,'measurement')):raise ValueError('duplicate report id')
            n.put((i,'measurement'),row,[i],scope='historical-measurement')
            self.observed.append(i)
            n.link(map_key,(i,'routing'),watch=('value','sources','status','scope'))
            examine=[(i,'routing')]
        elif row['role'] in ('map','withdraw'):
            m=dict(map=row['map'],version=row['version']) if row['role']=='map' else None
            n.put(map_key,m,[i],scope='official-map')
            examine=n.children(map_key)
        for key in examine:
            report=key[0]
            prior=n.get((report,'measurement'))
            cur=n.get(map_key,{})
            upstream=n.record(map_key)
            refs=upstream['sources'] if upstream else []
            match=bool(old.name(prior) and old.name(prior)==old.name(cur))
            warn=match and None not in (cur.get('version'),prior['version']) and prior['version']!=cur['version']
            # Even a positive match is only a lead, never authority to reuse a measurement.
            n.put(key,dict(same_name=match,version_alert=warn),refs+[report],
                  status='valid' if match and not warn else 'pending',scope='filename-clue')
        delta=n.commit()
        return dict(checked=[r for r,k in examine],patch=delta)

    def tables(self,legacy=False):
        q={'current':{},'review':{},'history':{}}
        for k in self.observed:
            h=self.net.get((k,'measurement'))
            q['history'][k]=h
            r=self.net.record((k,'routing'))
            val=r['value']
            current=[u for u in r['sources'] if u!=k]
            active=val['same_name'] if legacy else (r['status']=='valid' and r['scope']=='filename-clue')
            q['current' if active else 'review'][k]=dict(
                event=h['event'],official=current[0] if current else None,version_alert=val['version_alert'])
        return q
