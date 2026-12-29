"""Synthetic event oracle. No model, transport, archival labels or graph-internal eligibility helpers.

The independent component is solve() + Ledger: full synchronous rounds, starting empty.
Replay exercises both the selective public API and a same-start snapshot freshly adjudicated
on every settled tick. Counts are requests for supplied judgments, not real user costs.
"""
from itertools import product
from pathlib import Path
from local12 import require, read, write
from gate12 import UseGraph
from test_graph9 import row, doc

HERE=Path(__file__).resolve().parent
TASK='check'
NAMES='abcdefghijkl'
GROUPS={k:[] for k in NAMES}
GROUPS.update(e=[['a','b'],['c','d']],f=[['e']],h=[['i'],['g']],i=[['h']],k=[['j']],l=[['k']])
# Old and new inputs are synthetic. All named parents are read for their *use*.
EVENTS=[
    ('01','initial',None,None),
    ('02','unchanged',None,None),
    ('03','receipt_due','b','yes'),
    ('04','challenge','a','no'),
    ('05','challenge','c','unknown'),
    ('06','challenge','a','yes'),
    ('07','arrival',None,None),
    ('08','arrival','c','yes'),
    ('09','revoke_fact','a',None),
    ('10','challenge','e','no'),
    ('11','challenge','e','yes'),
    ('12','challenge','g','no'),
    ('13','challenge','g','yes'),
    ('14','challenge','j','yes'),
    ('15','fact_due','d',None),
    ('16','unchanged',None,None)
]


def solve(groups,allowed):
    """Map each independently derivable item to all earliest complete supports."""
    derivation={}
    for _ in groups:
        layer={}
        for key,options in groups.items():
            if key not in allowed or key in derivation:continue
            proofs=[tuple(group) for group in options if set(group)<=derivation.keys()]
            if not options or proofs:layer[key]=proofs or [()]
        if not layer:break
        derivation.update(layer)
    return derivation


def closure(seeds,reverse=False):
    seen=set(seeds)
    while True:
        before=len(seen)
        for k,options in GROUPS.items():
            parents={p for g in options for p in g}
            if reverse and k in seen:seen.update(parents)
            if not reverse and seen&parents:seen.add(k)
        if len(seen)==before:return seen


def expiry(k,t):
    return '03' if k=='b' and t<'03' else None


class Ledger:
    """No graph references. Only event inputs and explicit reviewer choices are recorded."""
    def __init__(self):
        self.state={}
        self.facts={}
        self.withdrawn=set()
        self.version={k:0 for k in NAMES}
        self.resolutions=dict.fromkeys(NAMES,'yes')
        self.receipts={}
        self.unexamined=False
        self.constraints={k:{} for k in NAMES}

    def tick(self,t,kind,key):
        self.at=t
        if kind=='revoke_fact':self.withdrawn.add(key)
        if t>='15':self.withdrawn.add('d')
        facts=solve(GROUPS,set(NAMES)-self.withdrawn)
        state={k:'revoked' if k in self.withdrawn else 'valid' if k in facts else 'pending' for k in NAMES}
        # A change of the selected factual proof changes the stored fact record,
        # even when its derived state remains valid. Check this separately.
        changed={k for k in NAMES if self.state.get(k)!=state[k] or self.facts.get(k)!=facts.get(k)}
        # A changed witness alone does not revoke the other registered branches.
        for k in NAMES:
            if self.state.get(k)!=state[k]:self.version[k]+=1
        self.state,self.facts=state,facts
        self.unexamined=kind=='arrival'
        return changed

    def target(self,kind,key,vote):
        self.unexamined=False
        if kind in ('challenge','arrival') and key:
            self.version[key]+=1
            if kind=='arrival':self.constraints[key]['incoming'+self.at]=[2]
        if vote:self.resolutions[key]=vote

    def issue(self,k):
        self.receipts[k]=(self.version[k],self.resolutions[k],expiry(k,self.at),
              {p:self.version[p] for group in GROUPS[k] for p in group})

    def expected(self,fresh=False):
        if self.unexamined:return {}
        if fresh:
            return solve(GROUPS,{k for k in self.facts if self.resolutions[k]=='yes'})
        usable={}
        for k,(version,vote,due,observed) in self.receipts.items():
            if (k not in self.facts or version!=self.version[k] or vote!='yes' or
                    (due and self.at>=due)):continue
            matched=[g for g in GROUPS[k] if all(observed[p]==self.version[p] for p in g)]
            if matched or not GROUPS[k]:usable[k]=matched
        return solve(usable,usable.keys())


def submit(g,k,vote,at):
    req=g.request_use(k,TASK)
    require(not req['over'] and not req['can_authorize'],'request error')
    g.review_use(req,actor='synthetic reviewer',reason='preassigned synthetic disposition',
                 decision=vote,cited=req['pins'],groups=GROUPS[k] or [[]],until=expiry(k,at))
    return req['tokens']


def start(g):
    return g.advance('01',[doc('base')],
        {k:row(k,source='base',use='act '+k,**({'until':'15'} if k=='d' else {})) for k in NAMES},GROUPS)


def compare(g,ref,*,fresh=False):
    expected=ref.expected(fresh=fresh)
    visits=0
    for k in NAMES:
        out=g.resolve(k,TASK)
        visits+=len(g.last_visits)
        require(set(g.last_visits)<=closure([k],True),'unrelated query')
        target=ref.state[k]
        if target=='valid' and k not in expected:target='pending'
        require((out['fact_state'],out['state'],out['can_authorize'])==
                (ref.state[k],target,k in expected),'state mismatch '+str([k,ref.at,target,out]))
        if k not in expected:
            require(not out['proof'] and not out['use'] and not out['support'],'held proof')
            continue
        require(out['use']=='act '+k and tuple(out['support']) in expected[k],'unexpected support')
        proof={item['key'] for item in out['proof']}
        require(proof==out['use_lines'].keys()==out['receipts'].keys() and k in proof
                and proof<=expected.keys(),'proof endpoints')
        for p in proof:
            require(out['use_lines'][p]=={'base':[1],**ref.constraints[p]},'qualifications absent')
            require(any(set(group)<=proof for group in expected[p]),'incomplete premise group')
    return dict(valid=sorted(expected),queries=len(NAMES),visits=visits)


def _repair(g,scope,decisions,t):
    # This driver sees the impact region and supplied direct judgments only.
    # Never read expected/actual comparisons, private graph stamps or a reference solution.
    # A recheck is requested when a previously accepted item has a full set
    # of available premises but its own permission is still absent.
    extra=[];tokens=0;queries=visits=0
    def ok(k):
        nonlocal queries,visits
        ans=g.resolve(k,TASK)['can_authorize']
        queries+=1
        visits+=len(g.last_visits)
        return ans
    while True:
        before=len(extra)
        for k in sorted(scope):
            if (g.table[k]['state']!='valid' or decisions[k]!='yes' or k in extra or ok(k)):continue
            if not GROUPS[k] or any(all(ok(p) for p in group) for group in GROUPS[k]):
                tokens+=submit(g,k,'yes',t)
                extra.append(k)
        if before==len(extra):break
    return extra,tokens,queries,visits


def sequence():
    local=UseGraph()
    ref=Ledger()
    decisions=dict.fromkeys(NAMES,'yes')
    trace=[]
    for t,kind,key,vote in EVENTS:
        changed=ref.tick(t,kind,key)
        stage=dict(at=t,event=kind,key=key,decision=vote,changed_fact_records=sorted(changed),
                   valid_facts=len(ref.facts))
        if kind=='initial':info=start(local)
        else:
            docs=[doc('incoming'+t,t)] if kind=='arrival' else []
            rows={key:row(key,'revoked',source='base',use='act '+key)} if kind=='revoke_fact' else {}
            info=local.advance(t,docs,rows,{})
        require(set(info['changed'])==changed,'unexpected factual record drift '+repr((t,changed,info)))
        if kind=='arrival':
            stage['before_screen']=compare(local,ref)
            require(not stage['before_screen']['valid'],'unexamined source bypassed')
            found=local.screen_changes(local.frontier()['ticket'],
                    {'incoming'+t:({key:[2]} if key else {})},reviewer='source reviewer',reason='synthetic coverage')
            require(set(found)==closure([key] if key else []),'arrival scope')
        if kind=='challenge':
            found=local.challenge(key,'new interpretation',reviewer='reviewer')
            require(set(found)==closure([key]),'challenge scope')
        ref.target(kind,key,vote)
        if vote:decisions[key]=vote
        stage['before_review']=compare(local,ref)
        full=UseGraph.restore(local.snapshot())
        require(compare(full,ref)==stage['before_review'],'baseline drift')
        direct=list(NAMES) if kind=='initial' else [key] if vote else []
        direct_tokens=0
        for k in direct:
            direct_tokens+=submit(local,k,decisions[k],t)
            ref.issue(k)
        stage['after_direct']=compare(local,ref)
        scope=set(local.affected(keys=set(info['changed'])|set(direct)))
        require(scope==closure(changed|set(direct)),'incomplete impact set')
        extra,extra_tokens,probes,probe_visits=_repair(local,scope,decisions,t)
        for k in extra:ref.issue(k)
        after=compare(local,ref)
        reissued=[k for k in NAMES if full.table[k]['state']=='valid']
        full_tokens=sum(submit(full,k,decisions[k],t) for k in reissued)
        check=compare(full,ref,fresh=True)
        stalled=set(check['valid'])-set(stage['after_direct']['valid'])
        require(set(stage['after_direct']['valid'])<=set(check['valid']),'direct-only false authorization')
        require(after['valid']==check['valid'],'local recheck differs from full '+t)
        stage.update(impact=sorted(scope),direct=direct,extra=extra,full=reissued,
                     stalled_after_direct=sorted(stalled),after_repair=after,full_check=check,
                     local_tokens=direct_tokens+extra_tokens,extra_tokens=extra_tokens,full_tokens=full_tokens,
                     planner_queries=probes,planner_visits=probe_visits)
        local=UseGraph.restore(local.snapshot())
        stage['cold']=compare(local,ref)
        require(after==stage['cold'],'cold restart differs')
        trace.append(stage)
    def totals(events):
        res={field:sum(len(x[field]) for x in events) for field in
           ('direct','extra','full','stalled_after_direct')}
        res['local']=res['direct']+res['extra']
        res.update({field:sum(x[field] for x in events) for field in
                   ('local_tokens','extra_tokens','full_tokens','planner_queries','planner_visits')})
        res.update(events=len(events),stalled_ticks=sum(bool(x['stalled_after_direct']) for x in events),
            query_pairs=len(events)*len(NAMES),mismatches=0,settled_visits=sum(x['after_repair']['visits'] for x in events),
            frontier_reviews=sum(x['event']=='arrival' for x in events))
        return res
    return dict(nodes=len(NAMES),groups=GROUPS,trace=trace,including_initial=totals(trace),
                after_initial=totals(trace[1:]))


def combinations():
    # Four independent input decisions, including a deliberately absent receipt.
    # Both descendants are reviewed irrespective of those input choices.
    tally=dict(patterns=0,complete=0,blocked=0,fragmented=0,queries=0)
    for values in product(('yes','no','unknown',None),repeat=4):
        g=UseGraph()
        start(g)
        for k,v in zip('abcdef',values+('yes','yes')):
            if v:submit(g,k,v,'01')
        passed=[v=='yes' for v in values]
        first=all(passed[:2]);second=all(passed[2:])
        result=first or second
        tally['patterns']+=1
        tally['complete' if result else 'blocked']+=1
        if any(passed[:2]) and any(passed[2:]) and not result:tally['fragmented']+=1
        for key in 'ef':
            ans=g.resolve(key,TASK)
            require(ans['can_authorize']==result and (ans['state']=='valid')==result,'mixed alternatives')
            tally['queries']+=1
            if result:
                groups=[set('ab') if first else set(),set('cd') if second else set()]
                proof={x['key'] for x in ans['proof']} - set('ef')
                require(proof and proof in groups,'partial proof')
    return tally


def switch_only():
    # Contrast tick 09. No stale observation of c, so losing a changes the
    # selected witness, with no additional factual or use decision at e.
    g=UseGraph()
    start(g)
    for k in NAMES:submit(g,k,'yes','01')
    old=g.resolve('f',TASK)
    changed=g.advance('02',[],{'a':row('a','revoked',source='base',use='act a')},{})
    after=g.resolve('f',TASK)
    require(set(changed['changed'])==set('ae') and set(old['receipts'])==set('abef')
        and set(after['receipts'])==set('cdef') and all(
          old['receipts'][k]==after['receipts'][k] for k in 'ef'),'independent alternative stopped')
    return dict(changed=sorted(changed['changed']),old_proof=sorted(old['receipts']),
                new_proof=sorted(after['receipts']),additional_reviews=0)


def report():
    return dict(sequence=sequence(),truth_table=combinations(),switch_without_stale_branch=switch_only(),
      limits=['Synthetic external decisions and fixed dependency structure. No semantic correctness test. Local repair is an external test driver.',
              'Counts concern submitted use reviews. Shared source screening, planner, and diagnostic query costs are separate.',
              'Tokens count review request bodies only. A full comparator reissues all fact-eligible decisions on a same-start fork at every tick.'])


if __name__=='__main__':
    path=HERE/'oracle_result.json'
    result=report()
    if path.exists():require(result==read(path),'result changed')
    else:write(path,result)
    print(result['sequence']['including_initial'],result['truth_table'])
