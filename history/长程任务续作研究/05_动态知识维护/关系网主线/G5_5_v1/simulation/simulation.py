"""Isolated offline exercise. No product clients, no graph imports, no authorization.
State digests detect accidental changes. Role labels simulate a trusted test harness.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import time

def enc(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',',':'), allow_nan=False).encode()

def fp(value):
    return sha256(enc(value)).hexdigest()

def need(cond, label):
    if not cond:
        raise ValueError(label)

def seal(obj):
    data=enc(obj)
    return data,sha256(data).hexdigest()

def unseal(data, digest):
    need(sha256(data).hexdigest()==digest, 'checkpoint drift')
    return json.loads(data)

class Board:
    """Per-issue resolution. A branch is an AND of required typed facts.
    Alternatives are ORed. This test does not parse natural-language supports.
    """
    def __init__(self):
        self.tickets={}
        self.state=dict(epoch=0, journal=[], issues={}, view={},gap_until=0)
    def log(self,what,key):
        self.state['journal'].append([self.state['epoch'],what,key])
    def publish(self,n,view):
        s=self.state
        if n>s['epoch']+1:
            s['gap_until']=max(n,s['gap_until'])
            self.tickets.clear()
        need(n==s['epoch']+1, 'missing publication')
        s.update(epoch=n,view=deepcopy(view))
        for k,r in s['issues'].items():
            if r['status']=='resolved' and r['binding']!=self.bind(r):
                r.update(status='open',resolution=None)
                self.log('reopened',k)
        self.tickets.clear()
    def add(self,draft,rev,sentence,purpose,change,alternatives):
        need(bool(alternatives) and all(alt for alt in alternatives),'empty support')
        identity=[self.state['view']['scope'],draft,rev,sentence,purpose,change]
        key=fp(identity)
        cur=self.state['issues'].get(key)
        if cur:
            need(cur['groups']==alternatives,'cannot replace evidence silently')
            return key
        self.state['issues'][key]=dict(identity=identity,groups=deepcopy(alternatives),status='open',resolution=None)
        self.log('opened',key)
        return key
    def bind(self,r):
        v=self.state['view']
        attrs=['scope','purpose','constraints','permission','reader','rule','notices','window']
        subject={k:v[k] for k in attrs}
        subject.update(current=v['drafts'].get(r['identity'][1]),key=r['identity'],
            inputs={k:v['facts'].get(k) for group in r['groups'] for k in group})
        return fp(subject)
    def inspect(self,key):
        r=self.state['issues'][key]; v=self.state['view']
        if self.state['gap_until']>self.state['epoch']:return dict(status='gap',read=[])
        if not v['permission']:return dict(status='blocked',read=[])
        if [v['scope'],v['purpose']]!=[r['identity'][j] for j in (0,4)]:
            return dict(status='scope',read=[])
        if v['drafts'].get(r['identity'][1])!=r['identity'][2]:return dict(status='superseded',read=[])
        live=[];read=set()
        for branch in r['groups']:
            for k in branch:
                f=v['facts'].get(k)
                if f and f['visible']:read.add(k)
            if all(k in read and v['facts'][k]['valid'] and v['facts'][k]['purpose']==v['purpose'] for k in branch):
                live.append(branch)
        status='supported' if live and not v['notices'] else 'pending'
        return dict(status=status,read=sorted(read),live=live)
    def request(self,key):
        r=self.state['issues'][key]
        if r['status']!='open':return None
        ticket=dict(key=key,epoch=self.state['epoch'],fingerprint=self.bind(r),check=self.inspect(key))
        self.tickets[key]=deepcopy(ticket)
        return ticket
    def finish(self,ticket,actor):
        if actor not in ('owner-fixture','registered-fixture') or not ticket:return False
        key=ticket['key'];r=self.state['issues'][key]
        if (self.tickets.get(key)!=ticket or r['status']!='open' or ticket['epoch']!=self.state['epoch']
            or self.bind(r)!=ticket['fingerprint'] or self.inspect(key)!=ticket['check']
            or ticket['check']['status']!='supported'):return False
        r.update(status='resolved',resolution=deepcopy(ticket['check']['live']),binding=ticket['fingerprint'])
        self.log('resolved',key)
        self.tickets.pop(key)
        return True
    def current(self,key):
        row=self.state['issues'][key]
        return (self.state['gap_until']<=self.state['epoch'] and row['status']=='resolved' and row['binding']==self.bind(row))
    def save(self):
        return seal(self.state)
    @classmethod
    def load(cls,data,digest):
        obj=cls()
        obj.state=unseal(data,digest)
        return obj

def evaluate(job,m):
    """Closed deterministic fixtures only, never real-world approvals or model calls."""
    used={}
    def get(k):
        used[k]=m.get(k)
        return m.get(k)
    if job=='study':
        import csv,io
        def read(p,key,field):
            matches=[r[field] for r in csv.DictReader(io.StringIO(get(p))) if r['id']==key]
            need(len(matches)==1,'study row')
            return matches[0]
        cohort=read('inputs/design.csv','main','cohort')
        hits=int(read('inputs/eval.csv',cohort,'hits'))
        n=int(read('inputs/eval.csv',cohort,'positives'))
        cutoff=float(read('inputs/audit.csv','release','cutoff'))
        return dict(action=['release' if 100*hits/n>=cutoff else 'pause'],cohort=cohort,recall=100*hits/n),sorted(used)
    if job in ('plugin','tag'):need(get('archive/operations.md'),'unbound policy')
    if job=='plugin':
        mode=get('enabled.txt')
        if mode=='off':
            need(get('002.txt')=='noop_when_disabled','plugin rule')
            action=[]
        else:
            need(mode=='on' and get('001.txt')=='register_first','plugin mode')
            action=['register',get('003-02.txt')]
        return dict(action=action,songCount=None),sorted(used)
    if job=='tag':
        actor=get('actor.txt')
        need(get('003-02.txt')=='songCount','result type')
        if actor is None:return dict(action=['hold'],songCount=None),sorted(used)
        if actor=='empty_user':
            need(get('003-01.txt')=='per_library','access rule')
            n=0
        else:
            need(actor=='background' and get('003-03.txt')=='aggregate','actor')
            a,b=[int(x[1:]) for x in get('counts.txt').split('_')]
            n=a if get('filter.txt')=='one' else a+b
        return dict(action=['report'],songCount=n),sorted(used)
    if job=='test':
        selected=get('source')
        number=int(get(selected))
        return dict(action=['allow' if number>=78 else 'hold'],value=number), sorted(used)
    raise ValueError('unregistered calculation')

def event(epoch,job,docs,**overrides):
    obj=dict(epoch=epoch,job=job,docs=docs,scope='single',purpose='current',reader='writer',acl='p1',
             grant=True,conditions='valid-window',rule='v1',constraints='internal',clear=False,version={})
    obj.update(overrides)
    return obj

MODES=('full','text','decision')
KNOWN={'plugin':set(['archive/operations.md','enabled.txt','002.txt','001.txt','003-02.txt','note.txt']),
       'tag':set(['archive/operations.md','actor.txt','003-01.txt','003-02.txt','003-03.txt','filter.txt','counts.txt','note.txt']),
       'study':set(['inputs/eval.csv','inputs/design.csv','inputs/audit.csv']),
       'test':set(['source','east','west','notes'])}

class Cache:
    """Simulation. The caller context is explicit; a digest alone is never sufficient.
    Serializations account for a simulated private state and a visible caller workspace.
    """
    def __init__(self,mode):
        need(mode in MODES,'mode')
        self.mode=mode
        self.state=dict(epoch=0,version={},digest={},slot=None,rights=None,current={})
        self.meter=Counter()
        self.ns=Counter()
        self.last=None
        self.replay_bytes=0
    def save(self):return seal(self.state)
    @classmethod
    def load(cls,mode,data,digest):
        obj=cls(mode)
        obj.state=unseal(data,digest)
        obj.state.update(current={},slot=None)  # A restored process starts cold.
        return obj
    def step(self,e,visible=None):
        t0=time.perf_counter_ns()
        s=self.state;c=self.meter;n=e['epoch'];job=e['job']
        need(n>s['epoch'],'non-increasing publication')
        need(job in KNOWN,'unknown task')
        gap=n!=s['epoch']+1
        if e['clear'] or gap:
            s.update(current={},slot=None);self.replay_bytes=0
        if gap:c['gaps']+=1
        scope=fp([e[k] for k in ('scope','reader','acl','grant','purpose')])
        context=fp([scope,job,e['conditions'],e['rule'],e['constraints']])
        if s['rights']!=scope:
            s.update(slot=None,current={});self.replay_bytes=0
        s['rights']=scope
        if not e['grant'] or e['purpose'] in ('external','revoked'):
            s.update(epoch=n,digest={},version={},slot=None,current={})
            c['blocked']+=1;self.replay_bytes=0
            self.last=dict(status='blocked',epoch=n,proof=[],body={})
            self.account(self.last,t0,0)
            return self.last
        docs=e['docs']
        hashes={p:fp(text) for p,text in docs.items()}
        versions={p:fp([digest,e['version'].get(p,0)]) for p,digest in hashes.items()}
        delta={p for p in versions.keys()|s['version'].keys() if versions.get(p)!=s['version'].get(p)}
        c.update(checked_files=len(hashes),published_bytes=sum(len(v.encode()) for v in docs.values()),
                 changed=len(delta),releases=1)
        visible=s['current'] if visible is None else visible
        permit=lambda p:(self.mode!='full' and not gap and not e['clear'] and
                s['version'].get(p)==versions[p] and p in s['current'] and
                visible.get(p)==s['current'][p] and fp(visible[p])==hashes[p])
        retained={p:visible[p] for p in docs if permit(p)}
        send={p:v for p,v in docs.items() if p not in retained}
        reconstructed=retained|send
        need(reconstructed==docs,'missing body')
        flags=sorted(set(docs)-KNOWN[job])
        slot=s['slot']
        can_reuse=bool(self.mode=='decision' and not flags and not gap and slot and
                slot['context']==context and all(versions.get(k)==v for k,v in slot['inputs'].items()))
        before=time.perf_counter_ns()
        c.update(checked_slots=int(slot is not None),retained_items=len(retained),resend_items=len(send))
        if flags:
            s['slot']=None
            result=None;proof={};status='pending-new-source'
            c['pending']+=1
        elif can_reuse:
            result=slot['result'];proof=slot['inputs'];status='current';c['hits']+=1
        else:
            result,used=evaluate(job,reconstructed)
            proof={p:versions.get(p) for p in used}
            if self.mode=='decision':s['slot']=dict(context=context,result=deepcopy(result),inputs=proof)
            status='current';c['evaluations']+=1
        after=time.perf_counter_ns()
        self.ns.update(maintain=before-t0,validate=after-before)
        s.update(epoch=n,version=versions,digest=hashes,current=reconstructed)
        # One framed, decodable reply in the simulated handoff. Hashes in the
        # proof are current/absence receipts, never a replacement for visible text.
        reply=dict(status=status,epoch=n,purpose=e['purpose'],value=result,proof=proof,body=send,
                   reuse=sorted(retained),unexamined=flags)
        self.last=deepcopy(reply)
        self.account(reply,after,sum(len(v.encode()) for v in retained.values()))
        return deepcopy(reply)
    def account(self,reply,start,replayed):
        c=self.meter
        c['turns']+=1
        payload=enc(reply)
        # Separate pressure estimate if all earlier simulated responses are appended once
        # per visible request, with one consumption after each read.
        self.replay_bytes+=len(payload)
        c['append_context_bytes']+=self.replay_bytes
        c.update(response_bytes=len(payload),new_body_bytes=sum(len(t.encode()) for t in reply['body'].values()),
                 retained_body_bytes=replayed,context_bytes=replayed+len(payload))
        blob,sig=self.save()
        c['peak_client_body_bytes']=max(c['peak_client_body_bytes'],sum(len(v.encode()) for v in self.state['current'].values()))
        c['peak_aux_bytes']=max(c['peak_aux_bytes'],len(enc({k:v for k,v in self.state.items() if k!='current'})))
        c['max_state_bytes']=max(c['max_state_bytes'],len(blob))
        c['checkpoint_write_bytes']+=len(blob)+len(sig)
        need(unseal(blob,sig)==self.state,'dump/reload')
        c['checkpoint_read_bytes']+=len(blob)+len(sig)
        self.ns['record']+=time.perf_counter_ns()-start
