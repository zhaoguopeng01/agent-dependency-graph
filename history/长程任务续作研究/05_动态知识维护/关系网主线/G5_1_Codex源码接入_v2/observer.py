"""Independent of fixture position and preplanned actions. Typed file schema remains explicit."""
from endpoint import Current,Endpoint as Base
from safe import check
from local_r1 import read,Q
from pilot import now
import re
SCHEMA={
    '002':(['002','001','003-02'],['enabled.txt','note.txt']),
    '003-01':(['003-01','003-02','003-03'],['actor.txt','filter.txt','note.txt'])}
class Observer:
    def __init__(self,work,worker):
        self.work=work;self.worker=worker
        self.order=None;self.seen=[];self.current=Current()
    def step(self,call,published):
        if published is not None:
            check(published==read(self.work/Q),'unbound publication')
            if not self.seen:
                check(published in SCHEMA,'unexpected initial scope')
                self.order,self.fields=SCHEMA[published]
            if not self.seen or published!=self.seen[-1]:
                check(self.order[len(self.seen)]==published,'unexpected transition')
                self.seen.append(published)
        if not self.seen:return None,{},[]
        fields=[key+'.txt' for key in self.seen]+self.fields
        values={k:read(self.work/k) for k in fields}
        values[Q]=self.seen[-1]
        f=self.work/'offer.txt'
        data=dict(published=published,values=values,offer=read(f) if f.exists() else None)
        msg,rec=self.worker.send(data)
        rec['frame']=data
        self.current.change(call,msg)
        return msg,rec,self.current.active([self.seen[-1]])
class Endpoint(Base):
    def attach(self,work,worker,run):
        self.obs=Observer(work,worker)
        self.run=run
        self.consumed=set()
    def process(self,frame,tic):
        check(set(frame)=={'thread','turn','call','queue'},'unexpected fields')
        check((frame['thread'],frame['turn'])==self.run.scope(),'wrong scope')
        call=frame['call']
        check(re.fullmatch('[a-zA-Z0-9_.-]{1,180}',call),'bad identifier')
        if self.cache and self.cache[0]==frame:return self.cache[1]
        check(call not in self.consumed,'superseded call')
        self.consumed.add(call)
        marker,rec,views=self.obs.step(call,frame['queue'])
        out={key:frame[key] for key in ('thread','turn','call')}
        out['views']=views
        self.run.append(dict(t=tic,frame=frame,record=rec,new=marker,views=views,done=now()))
        self.cache=(frame,out)
        return out
