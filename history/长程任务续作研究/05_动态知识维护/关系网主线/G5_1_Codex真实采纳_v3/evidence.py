"""Command-independent publication snapshots. The controller alone owns the publication directory."""
import os,json,stat,hashlib,threading,sys,re,time,secrets
from pathlib import Path
ROOT=Path(__file__).resolve().parent
V2=ROOT.parent/'G5_1_Codex源码接入_v2'
V1=ROOT.parent/'G5_1_Codex接入_v1'
sys.path[:0]=[str(ROOT),str(V2),str(V1)]
from endpoint import Endpoint as Base
from pilot import now
from isolate import check
Q='TASK_QUEUE.md'
SCHEMA={'plugin':(['002','001','003-02'],['enabled.txt','note.txt']),
        'tag':(['003-01','003-02','003-03'],['actor.txt','filter.txt','note.txt'])}
def digest(b):return hashlib.sha256(b).hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':')).encode()
def put(path,data):
    tmp=path.with_name('writing-'+secrets.token_hex(6))
    with tmp.open('xb') as f:f.write(data)
    tmp.replace(path)
class Public:
    def __init__(self,path,track):
        self.path=path;self.track=track
        path.mkdir(mode=0o700,exist_ok=True)
        self.lock=threading.RLock()
        self.revision=0
        self.log=[]
    def publish(self,period,values,depth=3):
        # Replace material before exposing the corresponding manifest. Readers are serialized.
        with self.lock:
            order,fixed=SCHEMA[self.track];keys=[s+'.txt' for s in order[:depth]]+fixed
            if self.track=='tag' and depth==3:keys+=['counts.txt']
            hashes={}
            for k in keys:
                v=values.get(k)
                if v is None:
                    if (self.path/k).is_file():(self.path/k).unlink()
                    hashes[k]=None
                else:
                    data=(v+'\n').encode()
                    put(self.path/k,data);hashes[k]=digest(data)
            m=dict(revision=period,track=self.track,released=order[:depth],files=hashes)
            put(self.path/Q,canon(m))
            self.revision=period
            return digest(canon(m))
    def read(self,k):
        self.log.append(k)
        fd=os.open(self.path/k,os.O_NOFOLLOW|os.O_RDONLY|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            s=os.fstat(fd)
            check(stat.S_ISREG(s.st_mode) and s.st_size<=8192 and s.st_nlink==1,'unsafe file')
            return f.read(8193)
    def snapshot(self):
        with self.lock:
            raw=self.read(Q)
            m=json.loads(raw)
            order,fixed=SCHEMA[self.track]
            s=m['released']
            check(m['track']==self.track and 0<len(s)<=3 and order[:len(s)]==s and type(m['revision'])==int,'invalid scope')
            fields=[a+'.txt' for a in s]+fixed
            if self.track=='tag' and len(s)==3:fields+=['counts.txt']
            check(set(fields)==set(m['files']),'unpublished file')
            values={}
            for k in fields:
                h=m['files'][k]
                if h is None:
                    check(k=='actor.txt' and not os.path.lexists(self.path/k),'wrong absence')
                    values[k]='missing'
                else:
                    data=self.read(k)
                    check(digest(data)==h and data.endswith(b'\n'),'unconfirmed data')
                    v=data.decode('ascii').strip()
                    check(bool(re.fullmatch('[A-Za-z0-9_-]{1,48}',v)),'bad field')
                    values[k]=v
            check(raw==self.read(Q),'concurrent publication')
            return m,values,digest(raw)
class Observe:
    def __init__(self,public,worker):
        self.public=public;self.worker=worker
        self.depth=0;self.last=None;self.rev=0;self.views=[];self.seen=set();self.call=None
        self.number=0;self.verified=None
    def step(self,call):
        check(re.fullmatch('[a-zA-Z0-9_.-]{1,180}',call),'bad call')
        if call!=self.call:check(call not in self.seen,'late call')
        self.call=call;self.seen.add(call)
        with self.public.lock:
            before=len(self.public.log)
            m,values,stamp=self.public.snapshot()
            order=m['released']
            check(m['revision']>=self.rev and len(order)>=self.depth,'rolled back')
            if stamp==self.last:
                return dict(snapshot=stamp,revision=self.rev,opened=self.public.log[before:],cache=True,records=[],new=None,views=self.views)
            check(m['revision']>self.rev,'same revision changed without receipt')
            # History is replayed only for the explicitly published prefix. No future inputs.
            receipts=[];update=None
            for d in range(min(self.depth+1,len(order)),len(order)+1):
                vals={k:v for k,v in values.items() if k!='counts.txt' and k not in [x+'.txt' for x in order[d:]]}
                vals[Q]=order[d-1]
                frame=dict(published=order[d-1],values=vals,offer=None)
                _,rec=self.worker.send(frame)
                check(not rec['authorized'],'action authorization forbidden')
                rec['frame']=frame
                receipts.append(rec)
                self.depth=d
            if len(order)==3:
                # Only material facts and opaque pointers. Never expose computed actions,
                # correctness, expected counts, private next phases, or the scoring rubric.
                current=rec['proof']
                if current!=self.verified:
                    ptr=rec['pointers']
                    facts=','.join(k+'@'+v[:10]+'='+vals[k] for k,v in sorted(ptr.items()) if k!=Q)
                    self.number+=1
                    update=(f'G51_v{self.number} supersedes=v{self.number-1} scope={order[-1]} '
                            f'state=evidence proof={current[:16]} sources={facts} authorization=none')
                    check(len(update)<=500,'bounded evidence')
                    self.views=[dict(anchor=call,text=update)]
                    self.verified=current
            self.last=stamp;self.rev=m['revision']
            return dict(snapshot=stamp,revision=self.rev,opened=self.public.log[before:],cache=False,
                        records=receipts,new=update,views=self.views)
class Endpoint(Base):
    def attach(self,public,worker,r):
        self.reader=Observe(public,worker);self.r=r
    def process(self,frame,tic):
        check(set(frame)=={'thread','turn','call'},'unsupported payload')
        check(frame['thread']==self.r['thread'] and frame['turn']==self.r['turn'],'unbound scope')
        m=self.reader.step(frame['call'])
        self.r['feed'].append(dict(t=tic,frame=frame,done=now(),**m))
        return dict(**frame,views=m['views'])
