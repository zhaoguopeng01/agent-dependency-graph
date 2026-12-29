"""G2. Scoped subscription graph, reversible branch evaluation, immutable audit trail."""
from collections import defaultdict
import heapq
import json

def ref(r):
    return r['id']+'@'+str(r['rev'])

def applicable(row,key,t):
    item,stage,aud=key
    return (row['target'] in ('*',item) and row.get('stage','*') in ('*',stage)
            and row.get('aud','*') in ('*',aud) and row.get('lo',0)<=t<=row.get('hi',float('inf')))

def semantics(row):
    return {k:v for k,v in row.items() if k!='layout'} if row else None

class Graph:
    def __init__(self):
        self.t=0
        self.archive=[]
        self.rows={}
        self.index=defaultdict(set)
        self.watch=defaultdict(set)
        self.timers=[]
        self.ver={}
        self.cache={}
        self.dirty=defaultdict(set)
        self.reasons=defaultdict(list)
        self.keys=defaultdict(set)
        self.subs={}
        self.hits=0

    def mark(self,key,comp,reason):
        self.dirty[key].add(comp)
        self.reasons[key].append((comp,reason))

    def notify(self,r,why):
        if not r or r['kind']=='rumor':
            return
        if r['kind']=='proof':
            for k in self.watch[r['id']]:
                self.mark(k,'qualification',why)
            return
        component={'fact':'facts','rule':'qualification','ban':'policy','permit':'policy'}[r['kind']]
        targets=self.cache.keys() if r['target']=='*' else self.keys[r['target']]
        for k in targets:
            if r.get('stage','*') in ('*',k[1]) and r.get('aud','*') in ('*',k[2]):
                self.mark(k,component,why)

    def change(self,uid,r):
        old=self.rows.get(uid)
        if semantics(old)==semantics(r):
            if r:self.rows[uid]=r
            return
        self.ver[uid]=self.ver.get(uid,0)+1
        if old:
            self.notify(old,'before:'+ref(old))
            self.index[old['target'],old['kind']].remove(uid)
            del self.rows[uid]
        if r:
            self.rows[uid]=r
            self.index[r['target'],r['kind']].add(uid)
            for at in (r.get('lo',0),r.get('hi',-1)+1):
                if at>self.t:
                    heapq.heappush(self.timers,(at,uid,self.ver[uid]))
            self.notify(r,'after:'+ref(r))

    def read(self,k,kinds):
        for target in ('*',k[0]):
            for kind in kinds:
                for uid in sorted(self.index[target,kind]):
                    self.hits+=1
                    row=self.rows[uid]
                    if applicable(row,k,self.t):yield row

    def compute(self,k,comp):
        if comp=='facts':
            facts=list(self.read(k,['fact']))
            values=set(row['value'] for row in facts)
            return dict(value=next(iter(values)) if len(values)==1 else None,
                        sources=sorted(map(ref,facts)),
                        issues=[] if len(values)==1 else ['conflict' if facts else 'missing'])
        if comp=='policy':
            policies=list(self.read(k,['ban','permit']))
            kinds={r['kind'] for r in policies}
            return dict(rules=sorted(map(ref,policies)),issues=[] if 'ban' not in kinds else
                        ['policy_conflict' if 'permit' in kinds else 'banned'])
        rules=list(self.read(k,['rule']))
        for uid in self.subs.get(k,set()):
            self.watch[uid].discard(k)
        # Even absent alternatives are watched for future availability.
        self.subs[k]={uid for r in rules for group in r['groups'] for uid in group}
        for uid in self.subs[k]:
            self.watch[uid].add(k)
        selected=set()
        problems=set()
        proof_state=[]
        for rule in rules:
            found=False
            for group in rule['groups']:
                valid=[]
                missing=[]
                for uid in group:
                    r=self.rows.get(uid)
                    self.hits+=1
                    if r and r['kind']=='proof' and applicable(r,k,self.t):
                        valid.append(ref(r))
                    else:
                        missing.append(uid)
                proof_state.append(dict(rule=ref(rule),group=group,missing=missing,valid=valid))
                if not missing and not found:
                    selected.update(valid)
                    found=True
            if not found:problems.add('unsupported')
        return dict(rules=sorted(map(ref,rules)),supports=sorted(selected),issues=sorted(problems),
                    alternatives=proof_state)

    def step(self,event):
        self.t+=1
        self.hits=0
        self.archive.append(json.loads(json.dumps(event)))
        while self.timers and self.timers[0][0]<=self.t:
            _,uid,v=heapq.heappop(self.timers)
            if self.ver[uid]==v:self.notify(self.rows[uid],'time:'+uid)
        for uid in event.get('drop',[]):self.change(uid,None)
        for r in event.get('put',[]):self.change(r['id'],r)
        out={}
        trace=dict(recomputed=[],components={},reasons={},observed={},references={},envelope=['covered','joint'])
        for x in event['ask']:
            k=(x,event.get('stage','draft'),event.get('aud','public'))
            if k not in self.cache:
                self.cache[k]={}
                self.keys[x].add(k)
                for comp in ['facts','policy','qualification']:self.mark(k,comp,'new context')
            dirty=sorted(self.dirty.pop(k,set()))
            state=self.cache[k]
            if dirty:trace['recomputed'].append(x)
            trace['components'][x]=dirty
            trace['reasons'][x]=self.reasons.pop(k,[])
            for comp in dirty:state[comp]=self.compute(k,comp)
            f,r,p=state['facts'],state['qualification'],state['policy']
            trace['observed'][x]=r['alternatives']
            issues=f['issues']+r['issues']+p['issues']
            if not event.get('covered',True):issues.append('incomplete')
            out[x]=dict(value=f['value'],sources=f['sources'],supports=r['supports'],
                        rules=sorted(r['rules']+p['rules']),issues=sorted(issues))
            trace['references'][x]=sorted(self.subs[k])
        any_issue=any(v['issues'] for v in out.values())
        for v in out.values():
            if event.get('joint') and any_issue and not v['issues']:v['issues']=['shared']
            v['action']='HOLD' if v['issues'] else 'GO'
        trace.update(candidate_reads=self.hits,active=len(self.rows),pending=[list(k) for k in sorted(self.dirty) if self.dirty[k]])
        return out,trace
