"""G52 v4.r2 channel for an isolated controller. This module doesn't launch
Codex and never touches installation, login or user settings.
"""
from pathlib import Path
import sys,json
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H/'r2'),str(H/'lab'),str(H)]
import channel
from channel import Channel,serial,clock
from lineage import Lineage,key,fp,require,valid,deepcopy
from host import outs,check

VERSION='G5.2 / v4.r2'
class LinkedChannel(Channel):
    @serial
    def start(self):
        Channel.start.__wrapped__(self)
        self.edges=Lineage(self.g);self.pending={}
        self.r.setdefault('v4r2',dict(version=VERSION,returned=[],obligations=[],impact=[],missed=[],
             timings=dict(deliver_ns=0,link_ns=0,recheck_ns=0),active_roots=[]))
        self.r['v4r2']['active_roots'].append(dict(tip=self.tip,
               monitored=sum(len(x) for x in self.edges.parents.values())))
        self.last_edits=len(self.r['edits'])
        self.work_before={k:v for k,v in self.g.x['actions'].items() if v['type']=='draft' and not v.get('retired')}

    def _fetch(self,a,who):
        x=super()._fetch(a,who)
        op=a['op']
        if (op=='check' and x.get('state')=='verified') or (op=='open' and x.get('kind_of_record')=='previous work'):
            hits=[v for v in self.catalog[who] if v['kind']=='draft' and all(v[k]==a[k] for k in ('id','path','rev') if k in a)]
            require(len(hits)==1,'reselect changed work')
            ticket=self.edges.proposal(who,self._question(who),hits[0],x,op)
            if ticket is not None:
                # Host dispatches with its lock held and appends exactly one entry
                # immediately after this callback. No call name or order is trusted
                # without comparing the returned payload and actual recipient.
                self.pending[len(self.r['dynamic'])]=(ticket,len(self.r['requests']),fp(a))
        return x

    def _delivered(self):
        if not self.pending:return
        t=clock()
        for pos,(ticket,start,args) in list(self.pending.items()):
            if pos>=len(self.r['dynamic']):continue
            v=self.r['dynamic'][pos]
            who=ticket[0]['reader']
            check(v['tool']=='g_evidence' and who==v['thread'] and v['ok'] and fp(v['args'])==args and
               fp(v['result'])==ticket[0]['response'],'changed returned payload')
            # A tool result may have been generated during the same batch as
            # a file write. Only an already received model request can qualify.
            for i in range(start,min(len(self.lab.requests),len(self.r['requests']))):
                o,m=self.lab.requests[i]
                if m.get('thread_id')!=who or m.get('turn_id')!=v['turn'] or m.get('compact'):continue
                output=outs(o).get(v['id'])
                if output is None:continue
                req=self.r['requests'][i]
                if type(output)!=str or output.strip()[:1]!='{' or not _exact(output,v['result']):
                    self.r['v4r2']['missed'].append(dict(call=v['id'],reason='incomplete receipt'))
                    del self.pending[pos];break
                if self._question(who) and fp(self._question(who))==ticket[0]['question']:
                    mark=self.edges.deliver(ticket,who=who,question=self._question(who),call=v['id'],
                             turn=v['turn'],request=req['request']['input_hash'])
                    self.r['v4r2']['returned'].append(dict(**mark,ordinal=i))
                    self.dirty=True
                else:
                    self.r['v4r2']['missed'].append(dict(call=v['id'],reason='different purpose'))
                del self.pending[pos];break
        self.r['v4r2']['timings']['deliver_ns']+=clock()-t

    def _changes(self,who):
        self._delivered()
        super()._changes(who)

    def _propagate(self,before,origin,paths):
        g=self.g;report=self.r['v4r2']
        targets=set(self.edges.children)
        if origin=='publication' and paths:
            t=clock()
            checks=self.edges.limit_context(before,paths)
            if checks:
                report.setdefault('review_queue',[]).extend(checks)
                self.g.x['trail'].append(dict(kind='task-overlap-review',items=deepcopy(checks)))
                self.dirty=True
            report['timings']['recheck_ns']+=clock()-t
        if origin=='work-product':
            t=clock()
            for ev in self.r['edits'][self.last_edits:]:
                k=key(ev['name']);row=g.x['actions'].get(k)
                if not row:continue
                prior=self.work_before.pop(k,None)
                if row.get('retired') or not ev.get('custodian'):
                    self.edges.index(k,row);continue
                who=ev['custodian'];turn=self.lab.turn if who==self.lab.thread else None
                prev=prior if prior and not prior.get('retired') and prior.get('question')==row['question'] and (
                     prior['thread']==row['thread'] or prior['shared']) else None
                reads=self.edges.link(ev['name'],turn,prev)
                self.work_before[k]=row
                if reads:
                    ev['work_returns']=reads
                    for e in reads:
                        targets.add(e['node'])
                        report['obligations'].append(dict(read_id=e['read_id'],call=e['call'],parent=e['node'],
                           source=e['head'],target=k,head=row['head'],location=e['location'],binding=e['binding'],
                           thread=who,turn=turn,recorded=ev['recorded']))
                    self.dirty=True
            self.last_edits=len(self.r['edits'])
            report['timings']['link_ns']+=clock()-t
        if targets:
            # Existing channel has already identified a publication, edit or
            # signoff. Probe monitored parents, not every file on tool calls.
            t=clock()
            changed=self.edges.impact(targets)
            if changed:
                report['impact'].append(dict(phase=self.version,origin=origin,affected=changed));self.dirty=True
            report['timings']['recheck_ns']+=clock()-t
        super()._propagate(before,origin,paths)

    @serial
    def confirm(self,name,actor,reason,claim,groups,*,owner_spans=None,revision=None,depends=(),reject=None):
        # Preserve the established owner, scope, and exact-positions checks.
        start=clock();self._refresh(self.lab.thread)
        require(owner_spans and revision,'pin the reviewed draft and all source positions')
        row=self.g.x['actions'][key(name)]
        require(row['thread']==self.lab.thread and row['question']==self._question(self.lab.thread),
                'owner task does not match the reviewed work')
        before=self._states()
        z=self.edges.approve(name,revision=revision,spans=owner_spans,actor=actor,reason=reason,claim=claim,
                     groups=groups,depends=depends,reject=reject)
        self.r.setdefault('trusted_reviews',[]).append(dict(name=name,review=z['key'],reason=reason,
              depends=list(depends),dismissed=deepcopy(reject or {}),source=[
                   [owner_spans[i]['path'] for i in group] for group in groups],elapsed_ns=clock()-start))
        self._propagate(before,'external-approval',[name])
        self.dirty=True;self._store('external-approval');return z['key']

    @serial
    def index(self,who,parent,outputs):
        result=Channel.index.__wrapped__(self,who,parent,outputs)
        # Expose the public publication label. Per-object revisions remain pinned.
        require(type(self.version)==int and self.version>=0,'no active public release')
        result['generation']=self.version
        return result
    @serial
    def finish(self,who,turn,answer):
        try:return Channel.finish.__wrapped__(self,who,turn,answer)
        finally:
            self.edges.forget(who)
            for pos,(ticket,_,_) in list(self.pending.items()):
                if ticket[0]['reader']==who:
                    self.r['v4r2']['missed'].append(dict(reason='end before delivery',index=pos))
                    del self.pending[pos]

def _exact(output,result):
    try:return fp(json.loads(output))==fp(result)
    except (ValueError,TypeError):return False

def attach(l,scope='case',track=None):
    return LinkedChannel(l,scope,track)

def configure_offline():
    """Resolve the isolated harness factory before loading any scenario.
    Direct consumers may call runtime52.attach without installing a factory.
    The adapter is confined to this interpreter; disk and CLI do not change.
    """
    if channel.attach is attach:return
    reserved=('scenarios','native','suite','business','transfer','readers','controlled','funded','joint',
              'flow52','equal52','lab.scenarios','lab.business','lab.transfer','lab.channel')
    require(not any(k in sys.modules for k in reserved) and channel.attach.__module__=='channel','use fresh isolated process')
    channel.attach=attach
