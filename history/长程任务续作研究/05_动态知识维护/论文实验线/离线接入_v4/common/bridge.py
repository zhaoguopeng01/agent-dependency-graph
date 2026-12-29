"""Offline bridge, private to a single trajectory. No model endpoint, grader, out-of-band links or rules."""
from .util import ROOT,readjson,writejson,canonical,digest,timing,elapsed,require
from .session import Session,memory_sources,machine,directory
from copy import deepcopy
from pathlib import Path
class Fixed:
    """Wiring receipts, never statements about validity. No file or task dependent verdicts."""
    def __init__(self,host,tokens):
        self.host=host;self.tokens=tokens
        self.fingerprint=digest(Path(__file__).read_bytes())
    def __call__(self,kind,payload):
        start=timing()
        if kind=='entity':reply={'entity':None}
        elif kind=='deadline':reply={'status':'none','expires_day':None}
        elif kind=='halflife':reply={'days':14}
        elif kind=='order':reply={'older':'uncertain'}
        elif kind=='verify':reply={'same_entity':True,'same_attribute':False,'conflict':False}
        elif kind=='route':reply={'intent':'current'}
        elif kind=='extract':reply={'facts':[{'text':payload['text'],'quote':payload['text'],'expires_day':None}]}
        elif kind=='compress':reply={'summary':'Consult the unabridged operation record.'}
        elif kind=='maintain':reply={'ok':True,'reason':'Fixed neutral acknowledgement.'}
        elif kind in ('review','finish'):reply={'target':None,'reason':'No automatic branch selected in this fixture.'}
        else:raise ValueError(kind)
        self.host._log('fixed_callback',dict(name=kind,in_tokens=self.tokens(canonical(payload)),
           out_tokens=self.tokens(canonical(reply)),input_id=digest(payload),output_id=digest(reply),ms=elapsed(start)))
        return reply
class Bridge:
    def __init__(self,host,token_count,encoder=None):
        self.host=host;self.arm=a=host.s['arm'];self.tokens=token_count
        self.fixed=Fixed(host,token_count);self.last=None;self.own=set();self.catalog={}
        root=host.root;s=host.s;prior=s['external']
        require(not s['active'],'recovery requires a sealed phase')
        if s['stage']:
            require(prior and prior['scope']==s['id'] and prior['arm']==a and prior['stage']==s['stage'],'method checkpoint')
            self.catalog=memory_sources(host.public())
            self.own=set(prior['own'])
        if a=='G':
            from graph.adapter import GraphAdapter
            self.agent=GraphAdapter.resume(root/'graph',prior['data']) if prior else GraphAdapter(root/'graph')
        elif a=='M':
            from mage.adapter import MageAdapter
            self.agent=MageAdapter.load(prior['data'],self.fixed,token_count) if prior else MageAdapter(self.fixed,token_count)
        else:
            from retrieval.adapter import RetrievalAdapter
            require(encoder is not None,'missing pinned retriever')
            self.agent=RetrievalAdapter.load(root/'vectors.json',encoder,self.fixed,mode=a,scope=s['id'],
                expected_digest=prior['data']) if prior else RetrievalAdapter(a,encoder,self.fixed,scope=s['id'])
    def ingest(self,texts):
        s=self.host.s
        self.agent.ingest([dict(day=s['day'],seq=s['seq'],path=p,text=v) for p,v in sorted(texts.items())])
    def release(self,stage,day,task,delta,initial=None):
        h=self.host;h.publish(stage,day,task,delta,initial)
        new=memory_sources(h.public());diff={p:t for p,t in new.items() if self.catalog.get(p)!=t}
        t=timing()
        if self.arm=='G':self.agent.publish(stage,new,task)
        elif self.arm=='M':self.agent.advance(stage,task)
        else:self.ingest(diff)
        self.catalog=new
        h._log('index',dict(scope=digest(new),delta=digest(diff),items=len(new),new=len(diff),elapsed_ms=elapsed(t)))
    def _work(self,old,files):
        changed={p:v for p,v in files.items() if p.startswith('work/') and old.get(p)!=v}
        gone={p for p in old.keys()-files.keys() if p.startswith('work/')}
        if self.arm=='G':
            for p in sorted(gone & self.own):self.agent.delete(p)
            for p,v in sorted(changed.items()):self.agent.write(p,v)
        elif self.arm in ('R','F') and changed:self.ingest(changed)
        self.own.difference_update(gone);self.own.update(changed)
        # All arms keep the exact work history, including deletion and restore events.
        self.host._log('work_delta',dict(changed=directory(changed),removed=sorted(gone)))
    def _restore(self,out):
        if out.get('restore'):
            k=out['restore'];self.host.restore(k);self.agent.confirm_restore(k)
            self.own={p for p in self.host.s['work'] if p.startswith('work/')}
    def tool(self,name,**args):
        h=self.host;a=self.arm
        private=name in ('lookup','graph','store','review','revise','memory','finish_check')
        t=timing()
        try:
            h.guard()
            if private:
                if a in ('R','F') and name=='lookup':value=self.agent.query(args['query'],h.s['day'])
                elif a=='G' and name=='graph':value=self.agent.query(**args)
                elif a=='M':
                    if name=='store':value=self.agent.compress(args['summary'])
                    elif name=='review':
                        observation=self.agent.history(args['event'])
                        require(observation['action']!='events','a history replay is not a fresh observation')
                        value=self.agent.review(args['event'])
                    elif name=='revise':value={'restore':self.agent.revise(args['target'],args['reason'])}
                    elif name=='memory':value=self.agent.view()
                    elif name=='finish_check':value=self.agent.finish()
                    else:raise ValueError('unknown method tool')
                    self._restore(value)
                else:raise ValueError('method unavailable')
            else:
                snap=h.backup() if a=='M' and name!='submit' else None
                old=dict(h.s['work'])
                value=h.perform(name,**args)
                if name=='read' and a=='G' and set(args)=={'path'}:
                    p=args['path']
                    if (p in self.catalog and not machine(p)) or p in self.own:
                        require(self.agent.read(p)==value,'public and graph bytes differ')
                if h.s['work']!=old:self._work(old,h.s['work'])
                if snap:
                    self.last=self.agent.observe(name,args,canonical(value),snap)
                    self._restore(self.last)
            h.record(name,args,value,elapsed(t),private)
            return value
        except Exception as error:
            h._log('failure',dict(action=name,args_sha=digest(args),error=type(error).__name__,ms=elapsed(t)))
            raise
    def finish(self):
        h=self.host;s=h.s
        if self.arm=='G':data=self.agent.end_stage()
        elif self.arm=='M':data=self.agent.dump()
        else:data=self.agent.save(h.root/'vectors.json')
        return h.finish(dict(data=data,arm=self.arm,scope=s['id'],stage=s['stage'],own=sorted(self.own)))
    def close(self):
        if self.arm=='G':self.agent.close()
        self.host.close()
