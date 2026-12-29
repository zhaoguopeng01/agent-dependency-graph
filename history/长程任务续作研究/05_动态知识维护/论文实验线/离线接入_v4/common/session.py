"""Trusted offline event store. Nothing in this module accepts a model client.
Only a view of accessible files may leave the trusted process. Caller owns the current seal.
"""
from pathlib import Path
import os,fcntl,difflib,secrets,time,unicodedata
from copy import deepcopy
from .util import digest,readjson,writejson,require,canonical,ROOT
MONEY=1_000_000_000 # integer nano-USD for simulation
UNIT=(750,75,4500) # GPT-5.4 mini, standard price (in, cached in, total out)
PUBLIC=('inputs','tools','archive')
PRIVATE=('work','scratch')
def valid(p,roots=PUBLIC+PRIVATE):
    require(type(p) is str and p==p.strip() and p.split('/')[0] in roots and '/' in p
        and not any(ord(c)<32 or c in '\\:' for c in p)
        and all(z not in ('','.','..') for z in p.split('/')), 'inaccessible path')
    return p
def checkfiles(files,roots):
    from .compute import _valid
    _valid(files)
    seen=set()
    for p,v in files.items():
        valid(p,roots)
        require(type(v) is str and '\x00' not in v,'need text')
        name=unicodedata.normalize('NFD',p).casefold()
        require(name not in seen,'ambiguous path')
        seen.add(name)
    for name in seen:
        parts=name.split('/')
        require(not any('/'.join(parts[:j]) in seen for j in range(1,len(parts))),'directory as file')
def machine(p):
    return p.startswith('inputs/') and (p.endswith('.scores.csv') or p.split('/')[-1]=='labels.delta.csv')
def memory_sources(files):
    out={}
    for p,v in files.items():
        if p.startswith('tools/'):continue
        if machine(p):out[p]=f'Data file {p}. UTF-8 bytes {len(v.encode())}. SHA256 {digest(v)}. Read the original with the public file tools.'
        elif v.strip():out[p]=v
    return out
def directory(files):
    return {p:{'bytes':len(s.encode()),'sha256':digest(s)} for p,s in sorted(files.items())}
def estimate(uncached,cached,output):
    require(all(type(z) is int and z>=0 for z in (uncached,cached,output)),'nonnegative integer tokens')
    return (uncached+cached)*UNIT[0]+output*UNIT[2],sum(x*y for x,y in zip((uncached,cached,output),UNIT))
class Session:
    def __init__(self,root,method,*,resume=None,limit=4*MONEY):
        self.root=Path(root).resolve()
        require(method in ('R','F','M','G') and self.root.is_relative_to((ROOT/'.local/tmp').resolve()),'lab scope')
        self.path=self.root/'host.json'
        if resume is None:self.root.mkdir(mode=0o700)
        self.lock=(self.root/'exclusive').open('a+b')
        try:
            fcntl.flock(self.lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            if resume is None:
                require(type(limit) is int and limit>0,'allowance')
                self.s=dict(id=secrets.token_hex(20),arm=method,stage=0,day=-1,seq=0,active=False,opening=None,
                    postings={},work={},inbox={},backups={},ledger=[],log=[],observations=[],
                    hold=None,spent=0,simulated=0,cap=limit,external=None)
                self._log('start',dict(arm=method,ceiling=limit))
            else:
                self.s=readjson(self.path)
                require(self.seal()==resume and self.s['arm']==method,'foreign or stale state')
                self.verify()
        except BaseException:
            self.close();raise
    def close(self):self.lock.close()
    def seal(self):return digest(self.s)
    def _log(self,name,info):
        s=self.s;log=s['log']
        row={'i':len(log),'stage':s['stage'],'at_ns':time.time_ns(),'kind':name,'detail':deepcopy(info),
             'previous':log[-1]['hash'] if log else s['id']}
        row['hash']=digest(row);log.append(row)
        writejson(self.path,s)
    def verify(self):
        s=self.s;previous=s['id']
        for i,r in enumerate(s['log']):
            body={k:v for k,v in r.items() if k!='hash'}
            require(i==r['i'] and r['previous']==previous and digest(body)==r['hash'],'log chain')
            previous=r['hash']
        require(s['spent']==sum(z['compare'] for z in s['ledger']) and s['simulated']==sum(z['simulated'] for z in s['ledger']),'ledger')
        receipts=[x for x in s['log'] if x['kind']=='received']
        require(len(receipts)==len(s['inbox']),'receipt count')
        for r in receipts:
            rec=s['inbox'][str(r['stage'])]
            require(rec['run']==s['id'] and digest(rec)==r['detail']['seal'] and r['previous']==rec['prior'],'receipt binding')
    def guard(self):
        s=self.s
        require(s['active'] and not s['hold'] and str(s['stage']) not in s['inbox'],'window closed or accounting pending')
        require(0<=time.time_ns()-s['opening']<3_600_000_000_000,'window expired or clock moved')
    def reserve(self,nin,nout):
        self.guard()
        require(0<nout<=8192 and nin+nout<=400_000,'request limits')
        s=self.s;bound=estimate(nin,0,nout)[0]
        if s['spent']+bound>s['cap']:
            self._log('refused',dict(bound=bound));raise ValueError('budget')
        s['hold']=dict(id=secrets.token_hex(12),bound=bound,maxin=nin,maxout=nout)
        self._log('reserve',s['hold']);return s['hold']['id']
    def settle(self,token,uncached,cached,out):
        s=self.s;h=s['hold']
        require(h and h['id']==token,'unknown hold')
        gross,net=estimate(uncached,cached,out)
        require(gross<=h['bound'] and uncached+cached<=h['maxin'] and out<=h['maxout'],'usage requires investigation')
        entry=dict(id=token,usage=[uncached,cached,out],compare=gross,simulated=net)
        s['spent']+=gross;s['simulated']+=net;s['hold']=None
        s['ledger'].append(entry);self._log('settle',entry)
    def publish(self,stage,day,task,delta,initial=None):
        s=self.s
        require(not s['active'] and not s['hold'] and type(stage) is int and stage>s['stage'] and
          type(day) is int and day>=s['day'] and day>=0 and type(task) is str and task.strip(),'release order')
        require(not initial or s['stage']==0,'no replacement workspace')
        public={**self.public(),**delta};checkfiles(public,PUBLIC)
        if initial:
            checkfiles(initial,PRIVATE);s['work']=dict(initial)
            # An inherited file is an external source. Its writable copy is not an observed authorship event.
            for p,v in initial.items():
                if p.startswith('work/'):
                    alias='archive/intake/'+p
                    require(alias not in public,'reserved intake alias');public[alias]=v
            checkfiles(public,PUBLIC)
        s.update(stage=stage,active=True,day=day,opening=time.time_ns(),seq=s['seq']+1,external=None)
        s['postings'][str(stage)]={'task':task,'day':day,'files':public}
        self._log('published',dict(files=directory(public),work=directory(s['work']),task=digest(task),day=day))
    def public(self,stage=None):
        s=self.s
        if not s['stage'] and stage is None:return {}
        r=s['postings'].get(str(stage if stage is not None else s['stage']))
        require(r is not None,'unpublished');return dict(r['files'])
    def view(self):
        s=self.s
        return {**self.public(),**s['work'],'CURRENT.md':s['postings'][str(s['stage'])]['task']}
    def backup(self):
        self.guard();s=self.s;key=digest([s['id'],len(s['log']),s['work']])
        s['backups'][key]=dict(s['work']);self._log('save_work',dict(key=key));return key
    def restore(self,key):
        self.guard();s=self.s
        require(s['arm']=='M' and key in s['backups'],'unrecognized restore target')
        s['work']=dict(s['backups'][key]);self._log('restore_work',dict(key=key))
    def submit(self):
        self.guard();s=self.s
        record=dict(run=s['id'],stage=s['stage'],prior=s['log'][-1]['hash'],public=digest(self.public()),
            files={p:v for p,v in s['work'].items() if p.startswith('work/')})
        s['inbox'][str(s['stage'])]=record
        self._log('received',dict(seal=digest(record)))
        return {'received':True}
    def finish(self,binding):
        s=self.s
        require(s['active'] and not s['hold'],'cannot checkpoint')
        s['external']=deepcopy(binding);s['active']=False
        self._log('closed',dict(delivered=str(s['stage']) in s['inbox'],binding=digest(binding),work=directory(s['work'])))
        self.verify();return self.seal()
    def record(self,name,args,value,ms,internal=False):
        s=self.s
        op=dict(name=name,args=deepcopy(args),result=deepcopy(value),stage=s['stage'])
        if not internal:
            if name=='events':
                # An addressable receipt. Do not recursively duplicate earlier transcripts.
                op_ref=dict(op,result=dict(replay=True,count=len(value),result_sha256=digest(value),
                                  prior_count=len(s['observations'])))
                s['observations'].append(op_ref)
            else:s['observations'].append(op)
        self._log('internal' if internal else 'tool',dict(name=name,op_sha256=digest(op),
             input_bytes=len(canonical(args).encode()),result_bytes=len(canonical(value).encode()),ms=ms))
    def perform(self,op,**a):
        self.guard()
        v=self.view();s=self.s
        if op=='submit':return self.submit()
        if op=='list':return directory(v)
        if op=='events':return deepcopy(s['observations'][a.get('start',0):a.get('end')])
        if op=='releases':return [dict(stage=int(k),day=z['day'],files=sorted(z['files'])) for k,z in sorted(s['postings'].items(),key=lambda kv:int(kv[0]))]
        if op=='search':
            return [[p,i,l] for p,t in sorted(v.items()) for i,l in enumerate(t.splitlines(),1) if a['needle'].casefold() in l.casefold()]
        if op=='diff':
            p=valid(a['path'],PUBLIC)
            return ''.join(difflib.unified_diff(self.public(a['stage']).get(p,'').splitlines(True),
                           v[p].splitlines(True),fromfile='archive/'+p,tofile=p))
        if op=='read':
            p=a['path']
            if 'stage' in a:
                public=self.public(a['stage'])
                text=s['postings'][str(a['stage'])]['task'] if p=='CURRENT.md' else public[p]
            else:text=v[p]
            lines=text.splitlines(True)
            lo=a.get('lo',1);hi=a.get('hi',len(lines))
            require(1<=lo and lo<=hi+1 and hi<=len(lines),'lines')
            return ''.join(lines[lo-1:hi])
        if op=='preview':return {p:v[p] for p in sorted(v) if p.startswith('work/')}
        if op in ('write','delete'):
            p=valid(a['path'],PRIVATE);new=dict(s['work'])
            if op=='delete':del new[p]
            else:new[p]=a['text']
            checkfiles(new,PRIVATE);s['work']=new;s['seq']+=1
            return dict(path=p,sha256=digest(new[p]) if p in new else None)
        if op=='compute':
            from .compute import run
            result=run(v,a['program'])
            self._log('computation',result['accounting'])
            if result['code']==0:
                obtained=result['files']
                require({p:v for p,v in obtained.items() if not p.startswith(('work/','scratch/'))}==
                      {p:v for p,v in v.items() if not p.startswith(('work/','scratch/'))},'public modification')
                new={p:t for p,t in obtained.items() if p.startswith(('work/','scratch/'))}
                checkfiles(new,PRIVATE);s['work']=new;s['seq']+=1
            return {k:result[k] for k in ('code','stdout','stderr')}
        raise ValueError('unsupported tool')
