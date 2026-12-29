"""Scoped signals, not truth of free text. Only 'off' or out-of-scope excludes a review.
A derived on is a review candidate, never a permission. Append-only topology per task snapshot.
"""
from common5 import Network,defaultdict
from graphlib import TopologicalSorter,CycleError
STATES={'on','off','unknown','conflict','outside'}
def fuse(xs,op):
    if not xs or not set(xs)<=STATES:raise ValueError('empty group or invalid signal')
    if op=='all':
        if 'outside' in xs:return 'outside'
        if 'off' in xs:return 'off'
        if 'conflict' in xs:return 'conflict'
        if 'unknown' in xs:return 'unknown'
        return 'on'
    if op!='any':raise ValueError('bad operation')
    # A contradiction on an applicable alternative is not a clean negative.
    if 'conflict' in xs:return 'conflict'
    if 'on' in xs:return 'on'
    if 'unknown' in xs:return 'unknown'
    if 'off' in xs:return 'off'
    return 'outside'
def needs(status):
    if status not in STATES:raise ValueError('invalid state')
    return status in ('on','conflict','unknown')
def validate(facts):
    for name,item in facts.items():
        if not isinstance(name,str) or not name or name.startswith('@'):raise ValueError('invalid signal')
        if not isinstance(item,(list,tuple)) or len(item)!=2:raise ValueError('invalid argument')
        z,src=item
        if not isinstance(z,str) or z not in STATES or not isinstance(src,(list,tuple)) or not all(isinstance(a,str) and a.strip() for a in src) or (not src and z!='unknown'):raise ValueError('invalid state or evidence')
def schema(facts,formula):
    validate(facts)
    if facts.keys()&formula.keys():raise ValueError('multiple producers')
    for y,groups in formula.items():
        if not isinstance(y,str) or not y or y.startswith('@') or not isinstance(groups,(list,tuple)) or not groups:raise ValueError('malformed alternatives')
        for group in groups:
            if not isinstance(group,(list,tuple)) or not group or not all(isinstance(x,str) and (x in facts or x in formula) for x in group):raise ValueError('invalid support')

def scan(facts,formula):
    """Non-persistent direct evaluation of a factored sum of products, no links."""
    schema(facts,formula)
    vals={x:v[0] for x,v in facts.items()}
    order=TopologicalSorter({k:tuple(x for group in gs for x in group) for k,gs in formula.items()})
    for y in order.static_order():
        if y not in formula:continue
        choices=formula[y]
        vals[y]=fuse([fuse([vals[x] for x in group],'all') for group in choices],'any')
    return vals
class Branches:
    def __init__(self,net,namespace,facts,formula):
        if net.mode!='AB' or net._open or not namespace:raise ValueError('expect closed AB')
        schema(facts,formula)
        self.n=net;self.ns=namespace;self.inputs=frozenset(facts)
        self.ops={};self.args={};self.counts=[];self.ends=[]
        if self.inputs & formula.keys():raise ValueError('multiple producers')
        for target,groups in formula.items():
            if not groups:raise ValueError('unsupported conclusion')
            tmp=[]
            for i,group in enumerate(groups):
                g='@'+target+'/'+str(i)
                if not group or not set(group)<=(self.inputs|formula.keys()):raise ValueError('unbound')
                self.ops[g]='all';self.args[g]=tuple(dict.fromkeys(group));tmp.append(g)
            self.ops[target]='any';self.args[target]=tuple(tmp)
        if any(x.startswith('@') for x in self.inputs|formula.keys()):raise ValueError('reserved')
        try:self.order=tuple(x for x in TopologicalSorter(self.args).static_order() if x in self.ops)
        except CycleError:raise ValueError('unresolved cycle: require independent support') from None
        if any(self.n.record(self.key(x)) for x in self.inputs|self.ops.keys()):raise ValueError('use fresh namespace for a new topology')
        self.apply(facts,True)
    def key(self,x):return (self.ns,x)
    def value(self,x):
        if x not in self.inputs and x not in self.ops:raise KeyError(x)
        row=self.n.record(self.key(x))
        return row['value']
    def apply(self,patch,init=False):
        validate(patch)
        if init and self.ends:raise ValueError('already initialized')
        if patch.keys()-self.inputs:raise KeyError('unknown leaf')
        n=self.n;n.begin(self.ns,len(n.trace)+1)
        todo=set();checked=[]
        def write(x,z,src):
            if z not in STATES or (not src and z=='on'):raise ValueError('missing support')
            key=self.key(x)
            n.put(key,z,src,status='pending',scope='locator')
            for space,child in n.children(key):
                if space==self.ns:todo.add(child)
        try:
            if init:
                for y,parents in self.args.items():
                    for x in parents:n.link(self.key(x),self.key(y),('value','status','scope'))
            for x,(z,src) in patch.items():write(x,z,src)
            for x in self.order:
                if not init and x not in todo:continue
                checked.append(x)
                # Parents are pointers. Trace back through active links at the requested epoch.
                write(x,fuse([self.value(p) for p in self.args[x]],self.ops[x]),self.args[x])
            n.commit()
        except Exception:
            n.abort();raise
        self.counts.append([len(patch),len(checked),len(n.trace[-1]['patch'])]);self.ends.append(len(n.trace))
        return checked
    def trace(self,x,epoch):
        if x not in self.inputs and x not in self.ops:raise KeyError(x)
        end=self.ends[epoch]
        links=self.n.links_at(end)
        out={}
        stack=[x]
        while stack:
            k=stack.pop()
            if k in out:continue
            key=self.key(k)
            r=self.n.at(key,end)
            assert r['status']=='pending'
            out[k]=[r['value'],r['sources']]
            for p in self.args.get(k,()):
                assert key in links[self.key(p)]
                stack.append(p)
        return out
