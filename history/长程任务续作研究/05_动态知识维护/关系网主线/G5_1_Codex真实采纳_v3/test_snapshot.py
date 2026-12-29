import sys,tempfile,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from evidence import Observe,Public,Endpoint,SCHEMA,put,canon,Q,ROOT
from task import cases
from worker_r1 import Revision
class Direct:
    def __init__(self,t):self.g=Revision(t)
    def send(self,x):return self.g.handle(x)
def reject(f):
    try:f()
    except (RuntimeError,OSError,ValueError,KeyError):return
    raise AssertionError('unverified event accepted')
def run(t):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        public=Public(d,t)
        c=cases(t)
        obs=Observe(public,Direct(t))
        reject(lambda:obs.step('bad0'))
        public.publish(1,c[0],1)
        assert not obs.step('first')['views']
        public.publish(2,c[0],2)
        future=SCHEMA[t][0][-1]+'.txt'
        put(d/future,b'not_yet_released\n')
        v=obs.step('other')
        assert future not in v['opened'] and not v['views']
        public.publish(3,c[0])
        first=obs.step('same');assert first['new'] and first['views']
        assert obs.step('same')['cache']
        public.publish(4,c[2])
        second=obs.step('same')
        assert second['new']!=first['new'] and second['new'] and not second['cache']
        assert not any(x in second['new'] for x in ('offer=','state=register_first','state=sum_one','state=zero'))
        reject(lambda:obs.step('first'))
        public.publish(3,c[0]);reject(lambda:obs.step('z'))
        public.publish(5,c[0]);m=json.loads((d/Q).read_bytes())
        m['released']=m['released'][::2];put(d/Q,canon(m));reject(lambda:obs.step('z'))
        public.publish(6,c[0]);(d/future).unlink();(d/future).symlink_to(d/'note.txt');reject(lambda:obs.step('z'))
        public.publish(7,c[0]);put(d/future,b'changed\n');reject(lambda:obs.step('z'))
        public.publish(8,c[0]);read=public.read;replaced=[False]
        def race(k):
            s=read(k)
            if k!=Q and not replaced[0]:
                replaced[0]=True;public.publish(9,c[0])
            return s
        public.read=race
        reject(lambda:obs.step('z'))
        public.read=read
        assert obs.step('z')['revision']==9
        from contextlib import nullcontext
        with nullcontext(Endpoint.__new__(Endpoint)) as e:
            e.attach(public,Direct(t),dict(thread='X',turn='Y',feed=[]))
            reject(lambda:e.process(dict(thread='X',turn='wrong',call='z'),0))
            reject(lambda:e.process(dict(thread='X',turn='Y',call='z',queue='fake'),0))
        print('PASS',t,'snapshot lock, hidden release, reprobe, changed same ID, replay, rollback, gap, symlink, tamper, race, provenance')
for track in SCHEMA:run(track)
