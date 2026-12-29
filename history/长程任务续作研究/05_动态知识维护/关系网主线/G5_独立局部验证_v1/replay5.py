"""Local, chronological methods. No scorer or historical answer imports."""
import json,sys
from time import process_time_ns,perf_counter_ns
from itertools import islice
from cases5 import HERE, inputs, prepare, recipe
sys.path.insert(0,str(HERE.parent/'G5_v1'))
from g5 import G5
METHODS=('direct','full','journal','content','G5')

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def clock():
    return process_time_ns(),perf_counter_ns()
def lapse(start):
    c,w=clock()
    return [(c-start[0])/1e6,(w-start[1])/1e6]

def scan(links,order,sources):
    dirty=set(sources)
    for k in order:
        if not dirty.isdisjoint(links[k]):dirty.add(k)
    return dirty

class State:
    def __init__(self,method):
        assert method in METHODS
        self.method=method
        self.graph=G5() if method=='G5' else None
        self.data={}; self.links={}; self.history=[]
    def save(self):
        if self.graph is not None:
            return encode(self.graph.checkpoint()).encode()
        if self.method=='journal':
            return encode(self.history).encode()
        return encode([self.data,self.links]).encode()
    @classmethod
    def load(cls,method,buf):
        obj=json.loads(buf)
        s=cls(method)
        if method=='G5':
            s.graph=G5.restore(obj)
            # Typed calculation cache is rebuilt from the archived bodies.
            for k in s.graph._heads:
                row=s.graph.state_of(k)
                assert row['current'] and not row['can_authorize']
                s.data[k]=json.loads(s.graph._body14(k))
                if row['role']!='source':s.links[k]=row['inputs']
        elif method=='journal':
            s.history=obj
            for values,edges in obj:s.data.update(values);s.links.update(edges)
        else:
            s.data,s.links=obj
        return s
    def step(self,code,raw,coarse=False):
        method=self.method;g=self.graph
        data=self.data
        src=prepare(code,raw,data,coarse)
        jobs,ends=recipe(code,src,coarse)
        assert not data or set(data)==set(src)|set(jobs)
        cold=not data
        changed={p for p,v in src.items() if cold or data[p]!=v}
        data.update(src)
        if g is not None:
            for p in sorted(changed):g.file(p,encode(data[p]))
            targets=set(jobs) if cold else set(g.source_changes(sorted(changed))) & jobs.keys()
        touched=[];dirty=set(changed)
        for k,compute in jobs.items():
            if g is not None:
                if k not in targets or (not cold and g.state_of(k)['current']):continue
            elif not cold and method!='full' and dirty.isdisjoint(self.links[k]):continue
            used=set()
            def read(p):
                used.add(p)
                return data[p]
            new=compute(data.__getitem__ if method=='full' else read)
            if method=='journal' or (method=='content' and (cold or data[k]!=new)):
                dirty.add(k)
            data[k]=new;touched.append(k)
            if method!='full':
                deps=sorted(used)
                assert deps
                if g is not None:
                    g.file(k,encode(new),'result',groups=[deps])
                else:self.links[k]=deps
        if method=='journal':
            self.history.append([{k:data[k] for k in list(changed)+touched},{k:self.links[k] for k in touched}])
        return sorted(changed),touched,ends
    def edges(self,keys):
        if self.graph is None:return self.links.copy()
        links={}
        for k in keys:
            state=self.graph.state_of(k)
            assert state['current'] and not state['can_authorize']
            links[k]=state['inputs']
        return links

def replay(code,method,coarse=False,n=None,*,frozen=None,restart=True,measure=False):
    # Cost includes data preparation, observation, updates, snapshots and optional restore.
    starts=clock()
    state=State(method)
    frames=iter(frozen) if frozen is not None else inputs(code)
    rows=[];cost=[]
    for t,(name,raw) in enumerate(islice(frames,n)):
        if t:starts=clock()
        changed,touched,ends=state.step(code,raw,coarse)
        run=lapse(starts)
        start=clock();buf=state.save();save=lapse(start)
        start=clock()
        if restart:restored=State.load(method,buf)
        restore=lapse(start) if restart else [0,0]
        cost.append([run,save,restore,len(buf),len(touched)])
        if not measure:
            jobs,_=recipe(code,state.data,coarse)
            refs=state.edges(jobs)
            if restart:
                assert restored.data==state.data and refs==restored.edges(jobs)
            if state.graph:
                assert all(state.data[k]==json.loads(state.graph._body14(k)) for k in state.data)
            rows.append(dict(label=name,values=state.data.copy(),refs=refs.copy(),changed=changed,
                         ran=touched,ends=ends,order=list(jobs),snapshot_bytes=len(buf)))
        if restart:state=restored
    return cost if measure else rows
