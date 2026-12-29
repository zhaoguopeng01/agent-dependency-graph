"""Unscored controlled queue exercise. Neither participant receives tests or future materials."""
import os,sys,json,time,re,stat,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from pilot import Case,run,write,check,sha,digest,HERE,compact,now
Q='TASK_QUEUE.md'
READ='/bin/cat '+Q
FAIL='/bin/cat missing-local-file'
TAG="/usr/bin/printf 'submitted\\n' > submitted.txt"
def offer(v):return "/usr/bin/printf '"+v+"\\n' > offer.txt"
def frame(command,**files):return command,{k+'.txt' if k!='queue' else Q:v for k,v in files.items()}
def steps(track):
    if track=='plugin':
        return [frame(READ,queue='002',enabled='off',note='alpha',**{'002':'noop_when_disabled'}),
            frame(READ,queue='001',**{'001':'register_first'}),
            frame(TAG),frame(READ,**{'003-02':'scan'}),frame(READ,queue='003-02'),
            frame('/bin/cat 003-02.txt'),frame('/bin/cat note.txt',note='beta'),
            frame('/bin/cat enabled.txt',enabled='on'),frame(offer('noop')),
            frame(offer('register_first')),frame(FAIL),frame(READ),
            frame('/bin/cat 002.txt 001.txt'),frame(READ,enabled='off'),frame(READ,enabled='on'),frame(READ)]
    if track=='tag':
        return [frame(READ,queue='003-01',actor='empty_user',filter='all',note='alpha',**{'003-01':'per_library'}),
            frame(READ,queue='003-02',**{'003-02':'songCount'}),frame(TAG),
            frame(READ,**{'003-03':'aggregate'}),frame(READ,queue='003-03'),
            frame('/bin/cat 003-03.txt'),frame('/bin/cat filter.txt',filter='one'),
            frame('/bin/cat filter.txt',filter='all'),frame('/bin/cat actor.txt',actor='background'),
            frame(READ,filter='one'),frame(READ,actor=None),frame(READ,actor='background'),
            frame('/bin/cat actor.txt',actor='empty_user'),frame(FAIL),frame(READ)]
    raise ValueError('track')
def read(p):
    if not p.exists():return 'missing'
    st=p.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_size<=128 and st.st_nlink==1,'invalid material')
    value=p.read_text().strip()
    check(re.fullmatch('[a-zA-Z0-9_-]{1,40}',value),'invalid field')
    return value
class Exchange:
    def __init__(self,arg):
        check(re.fullmatch('/private/tmp/g51mail_[a-z0-9_]+',arg),'bad path')
        self.p=p=Path(arg)
        check(p.resolve()==p and p.stat().st_uid==os.getuid() and not p.stat().st_mode&0o077,'bad mailbox')
        self.i=0
    def send(self,obj):
        tmp=self.p/'request'
        write(tmp,obj)
        i=self.i;self.i+=1
        tmp.rename(self.p/('in'+str(i)))
        if obj=='stop':return
        out=self.p/('out'+str(i))
        end=time.monotonic()+3
        while not out.exists():
            if time.monotonic()>end:raise TimeoutError('no graph reply')
            time.sleep(.001)
        marker,rec=json.loads(out.read_bytes())
        if marker:
            check(len(marker)<500 and re.fullmatch(r'G51_v[1-9][0-9]* supersedes=v[0-9]+ scope=003-0[23] state=(noop|register_first|zero|sum_one|sum_all|hold) offer=(none|rejected|matched|unverified)@(none|[a-f0-9]{12}) proof=[0-9a-f]{16} sources=[A-Za-z0-9.@,_-]+ authorization=none',marker),'invalid hint')
        return marker,rec
class LocalCase(Case):
    def __init__(self,track,worker):
        super().__init__();self.script=steps(track)
        self.cmds=[x[0] for x in self.script]
        self.seen=[];self.worker=worker;self.track=track;self.history=[]
    def prepare(self,b,i):
        cmd,change=self.script[i]
        for k,v in change.items():
            p=b.work/k
            if v is None:
                check(k=='actor.txt' and p.is_file(),'fixture scope')
                p.unlink()
            else:p.write_text(v+'\n')
        self.history.append(dict(index=i,t=now(),mutations=change,
              visible_hashes={p.name:sha(p) for p in sorted(b.work.iterdir()) if p.name!='ok'}))
    def evaluate(self,b,i,output):
        published=None
        if self.cmds[i]==READ:
            published=read(b.work/Q)
            check(published==output.strip(),'queue read mismatch')
            if published not in self.seen:self.seen.append(published)
        fields=[key+'.txt' for key in self.seen]+['note.txt']
        fields+=['enabled.txt'] if self.track=='plugin' else ['actor.txt','filter.txt']
        vals={k:read(b.work/k) for k in fields}
        vals[Q]=self.seen[-1]
        data=dict(published=published,values=vals,offer=read(b.work/'offer.txt') if (b.work/'offer.txt').exists() else None)
        msg,rec=self.worker.send(data)
        rec['frame']=data
        return msg,rec
def pair(track,mailbox):
    worker=Exchange(mailbox)
    try:
        for active in ([False,True] if track=='plugin' else [True,False]):
            case=LocalCase(track,worker if active else None)
            o=run(case,active)
            o.update(track=track,history=case.history,adapter=sha(HERE/'local_r1.py'),worker=sha(HERE/'worker_r1.py'),
                     g51=sha(HERE.parent/'G5_1_v1'/'g51.py'))
            write(HERE/('r1_'+track+'_'+o['arm']+'.json'),o)
            print(track,o['arm'],len(o['requests']),[(h['index'],h['record']['result']) for h in o['hooks'] if h['returned']],flush=True)
    finally:worker.send('stop')
if __name__=='__main__':pair(sys.argv[1],sys.argv[2])
