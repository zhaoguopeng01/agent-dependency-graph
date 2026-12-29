"""Adapter v1.r1. No changes to G5.1 or to the rules of the miniature."""
import sys,json,time,hashlib,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from worker import Engine,check_box,VERSION
class Revision(Engine):
    def __init__(self,track):
        super().__init__(track)
        self.revision=0
        self.active=None
        self.last_frame={}
        self.deps=set()
        self.verdict='none'
    def handle(self,frame):
        start=time.perf_counter_ns()
        values=frame['values'];offer=frame.get('offer')
        changed=any(self.last_frame.get(k)!=values.get(k) for k in self.deps)
        if changed:self.prev_offer=None
        _,rec=super().handle(frame)
        accepted=rec['steps'].get('decision',{}).get('accepted')
        if accepted is not None:self.verdict='matched' if accepted else 'rejected'
        if offer is None:self.verdict='none'
        if rec['result']=='hold':self.verdict='unverified'
        oid=hashlib.sha256((offer+'\n').encode()).hexdigest() if offer is not None else None
        marker=None
        state=(rec['proof'],oid,self.verdict)
        if self.depth==3 and self.active!=state:
            if oid and self.verdict in ('matched','rejected') and accepted is None:
                raise ValueError('cannot carry a stale receipt')
            self.revision+=1
            sources=','.join(k+'@'+v[:10] for k,v in sorted(rec['pointers'].items()))
            marker=(f'G51_v{self.revision} supersedes=v{self.revision-1} scope={self.previous} '
                    f'state={rec["result"]} offer={self.verdict}@{oid[:12] if oid else "none"} '
                    f'proof={rec["proof"][:16]} sources={sources} authorization=none')
            self.active=state
        self.last_frame=values.copy()
        self.deps=set(rec['pointers'])
        rec.update(offer_sha256=oid,verdict=self.verdict,adapter_us=(time.perf_counter_ns()-start)/1000)
        return [marker,rec]
if __name__=='__main__':
    engine=Revision(sys.argv[1])
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g51mail_') as root:
        print(root,flush=True)
        p=check_box(root)
        limit=time.monotonic()+240
        for i in range(100):
            path=p/f'in{i}'
            while not path.exists():
                if time.monotonic()>limit:raise TimeoutError('observer expired')
                time.sleep(.001)
            obj=json.loads(path.read_bytes())
            if obj=='stop':break
            response=engine.handle(obj)
            tmp=p/'sending'
            tmp.write_text(json.dumps(response,separators=(',',':')))
            tmp.rename(p/f'out{i}')
        print('closed',i,VERSION,engine.revision,flush=True)
