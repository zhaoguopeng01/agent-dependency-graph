"""Frozen G5.1 process. No RPC environment, future script, source tree of benchmark or grading input."""
import sys,os,json,time,re,hashlib,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'G5_1_v1'))
from g51 import G51,VERSION
from vault51 import Vault

# Interpretation of the typed miniature only. No executed source text.
def plugin_base(get):
    mode=get('enabled.txt')
    if get('002.txt')!='noop_when_disabled' or mode not in ('off','on'):return 'hold'
    return 'disabled' if mode=='off' else 'enabled'
def plugin_order(get):
    if get('001.txt')!='register_first':return 'hold'
    return get('availability')
def plugin_decision(get):
    if get('TASK_QUEUE.md')!='003-02' or get('003-02.txt')!='scan':return 'hold'
    return {'disabled':'noop','enabled':'register_first'}.get(get('sequence'),'hold')
def tag_base(get):
    subject=get('actor.txt')
    if get('003-01.txt')!='per_library' or subject not in ('empty_user','background'):return 'hold'
    return 'empty' if subject=='empty_user' else 'service'
def tag_format(get):
    if get('003-02.txt')!='songCount':return 'hold'
    return get('scope')
def tag_decision(get):
    if get('TASK_QUEUE.md')!='003-03' or get('003-03.txt')!='aggregate':return 'hold'
    actor=get('field')
    if actor=='empty':return 'zero'
    if actor=='service':return {'all':'sum_all','one':'sum_one'}.get(get('filter.txt'),'hold')
    return 'hold'
DATA={'plugin':(['002','001','003-02'],[{'availability':plugin_base},{'sequence':plugin_order},{'decision':plugin_decision}]),
      'tag':(['003-01','003-02','003-03'],[{'scope':tag_base},{'field':tag_format},{'decision':tag_decision}])}
class Engine:
    def __init__(self,track):
        self.nodes,self.rules=DATA[track];self.graph=G51();self.v=Vault()
        self.depth=0;self.last=None;self.number=0;self.values={};self.previous=None;self.prev_offer=None
    def handle(self,frame):
        tic=time.perf_counter_ns()
        released=frame['published']
        if released and released!=self.previous:
            if self.depth>=3 or released!=self.nodes[self.depth]:raise ValueError('out of sequence')
            self.depth+=1;self.previous=released
        if not self.depth:raise ValueError('unpublished')
        values=frame['values']
        allowed=set(self.nodes[j]+'.txt' for j in range(self.depth))|{'note.txt','TASK_QUEUE.md'}
        allowed.update(['enabled.txt'] if self.nodes[0]=='002' else ['actor.txt','filter.txt'])
        if set(values)!=allowed or values['TASK_QUEUE.md']!=self.previous:raise ValueError('visibility')
        jobs={k:fn for group in self.rules[:self.depth] for k,fn in group.items()}
        offer=frame.get('offer');offers={}
        if offer is not None and self.depth==3 and offer!=self.prev_offer:offers={'decision':offer}
        self.prev_offer=offer
        g=self.graph
        res=g.compute_batch(values,jobs,'nav-local-typed-projection-1',pure=tuple(jobs),offers=offers)
        steps=res['steps'];versions=res['versions'];last=list(jobs)[-1]
        value=g.checked_value(last,versions)
        proof=g.proofs[last]['digest'];head=self.v.tip
        if steps or res['changed']:
            head=self.v.commit(g)
            self.graph=self.v.restore(head,audit=True)
            if self.graph.checked_value(last,versions)!=value:raise ValueError('restore mismatch')
        links={k:sorted(g.proofs[k]['sources']) for k in jobs}
        pointers={}
        def visit(k):
            if k in jobs:
                for key in links[k]:visit(key)
            else:pointers[k]=g._heads[k]['version']
        visit(last)
        rejected=steps.get('decision',{}).get('accepted') is False
        marker=None
        if self.depth==3 and (self.last!=proof or rejected):
            self.number+=1
            sources=','.join(k+'@'+v[:10] for k,v in sorted(pointers.items()))
            marker=(f'G51_v{self.number} supersedes=v{self.number-1} scope={self.previous} '
                    f'state={value} offer={"rejected" if rejected else "none"} '
                    f'proof={proof[:16]} sources={sources}')
            self.last=proof
        rec=dict(version=VERSION,head=head,vault_bytes=self.v.size(),result=value,steps=steps,proof=proof,
                 links=links,pointers=pointers,changed=res['changed'],restored=bool(steps or res['changed']),
                 authorized=res['can_authorize'],microseconds=(time.perf_counter_ns()-tic)/1000)
        return [marker,rec]

def check_box(arg):
    if not re.fullmatch(r'/private/tmp/g51mail_[a-z0-9_]+',arg):raise ValueError('path')
    p=Path(arg)
    if p.resolve()!=p or p.stat().st_uid!=os.getuid() or p.stat().st_mode & 0o077:raise ValueError('permissions')
    return p
if __name__=='__main__':
    engine=Engine(sys.argv[1])
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='g51mail_') as root:
        print(root,flush=True)
        p=check_box(root)
        limit=time.monotonic()+190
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
        print('closed',i,VERSION,engine.number,flush=True)
