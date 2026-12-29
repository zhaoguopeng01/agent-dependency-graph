"""Independent local Sol regression. One prefix per case, no cross-case receipts."""
from lifecycle9 import *
from shared_s import put, pin
import argparse

def freeze(t,phase):
    modules=['maintain9.py','graph9.py','lifecycle9.py','live9.py']
    if phase=='write':modules+=['query9.py']
    return dict(t=t,phase=phase,modules={f:pin(HERE/f) for f in modules},
                consent=pin(HERE/'01_验收约定.md'),parent=pin(S/'SHA256SUMS'),
                prefix=pin(stage(t-1)/'G/state.json'),model=tr.identity(),limits=[TOTAL,OPEN,ONE])
class Meter:
    def __init__(self,root,live):
        self.logs=[];self.root=root;self.live=live
    @property
    def left(self):return TOTAL-sum(c['input']+c['output'] for c in self.logs)
    def can(self,prompt):return self.left>=tokens(prompt)+ONE+1500
    def query(self,role,prompt,schema,visible):
        folder=self.root/'calls'/('%02d-%s'%(len(self.logs)+1,role))
        require(self.can(prompt),'pre-call budget')
        if self.live:
            require(not folder.exists(),'no repeat')
            put(folder/'visible.json',dict(digest=visible))
        require(read(folder/'visible.json')==dict(digest=visible),'visible history drift')
        text,u=tr.isolated(prompt,schema,folder,not self.live)
        msg=json.loads(text)
        n=tokens(tr.bridge.fmt(msg))
        self.logs.append(dict(role=role,structured=n,**u))
        print(role,len(self.logs),u['input'],u['output'],n,'left',self.left,flush=True)
        if self.left<0:return None,'over_total'
        if n>ONE:return None,'over_output'
        return msg,''
def case(t,phase,live=False):
    root=HERE/'sol'/tag(t)
    def fixed(name,d,create=False):
        f=root/(name+'.json')
        if create:put(f,d)
        require(read(f)==json.loads(fmt(d)),name+' drift')
    require(t in (2,6) and phase in ('extract','write'),'case')
    if live:
        require(not (root/(phase+'_lock.json')).exists(),'no duplicate phase')
        if t==6:require((HERE/'sol/T2/check.json').is_file(),'T2 review first')
    # Always revalidate earlier responses, never regenerate them.
    g,d=historical(t)
    z,area,gap=desk(t);require(not gap,'unexpected discontinuity')
    live_ex=live and phase=='extract'
    fixed('extract_lock',freeze(t,'extract'),live_ex)
    p=plan(area,g)
    fixed('plan',p,live_ex)
    b=Meter(root,live_ex)
    changes,issue,partial=maintenance(p,b)
    fixed('extract',dict(changes=changes,issue=issue,partial=partial,usage=b.logs),live_ex)
    if issue or phase=='extract':return
    fixed('write_lock',freeze(t,'write'),live)
    up,rec=ingest(g,z,changes,p['sources'])
    pack0=handoff(d,area,g,p,up,partial)
    fixed('opening',dict(update=up,checked=rec,materials=pack0,state=g.snapshot()['sha']),live)
    b.live=live
    result=write_case(z,d,g,up,pack0,b)
    receipt=register(d,z,g,pack0,result,root/'files',live)
    require(len(set(x['thread'] for x in b.logs))==len(b.logs),'reused thread')
    summary=dict(t=t,usage=b.logs,spent=TOTAL-b.left,receipt=receipt,**result)
    fixed('result',summary,live)
    print(t,result['status'],summary['spent'],flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('t',type=int,choices=[2,6])
    ap.add_argument('phase',choices=['extract','write'])
    ap.add_argument('--live',action='store_true')
    args=ap.parse_args()
    if args.live:tr.install()
    case(args.t,args.phase,args.live)
