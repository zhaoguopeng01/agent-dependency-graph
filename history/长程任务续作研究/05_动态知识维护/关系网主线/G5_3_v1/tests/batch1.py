"""Acceptance 1. Immutable paired admissions + held-out condition and integrity perturbations."""
from pathlib import Path
import sys
H=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(H),str(H/'tests')]
from dataclasses import replace
from fixtures53 import *
from inherit53 import VERSION,validate,save
from g53 import classify
from collections import Counter

def historical():
    out=[];summary=Counter()
    for c in history():
        old,new=replay(c,False),replay(c,True)
        assert [v['accepted'] for v in old]==c['old']
        assert [v['content'] for v in old]==[v['content'] for v in new]==c['correct']
        expected=c['old'] if c['inline'] else [True]*len(new)
        assert [v['accepted'] for v in new]==expected
        for a,b in zip(old,new,strict=True):
            assert a['bindings']==b['bindings'] and a['original']==b['original']
            b.update(old=a['accepted'],before=a['at_entry'])
            fixed=b['accepted'] and not b['old']
            if fixed:assert b['roles']['cited']['policy']==[HIST] and not c['inline']
            if b['content'] and not b['accepted']:assert b['roles']['unresolved']==['003-01.txt']
            assert b['accepted'] or b['at_entry']!='verified' or b['t']==2
            summary.update(n=1,g52=int(b['old']),g53=int(b['accepted']),recovered=int(fixed),
                  correct=int(b['content']),wrong_accepted=int(not b['content'] and b['accepted']),
                  still_unrelated=int(b['content'] and not b['accepted']),
                  carried_before=int(b['before']=='verified'),carried_after=int(b['at_entry']=='verified'))
        out.append(dict(name=c['name'],track=c['track'],policy='inline' if c['inline'] else 'archived',
                        origin=c['path'],rows=new))
    assert summary==dict(n=42,g52=24,g53=34,recovered=10,correct=36,wrong_accepted=0,still_unrelated=2,carried_before=4,carried_after=6)
    return dict(summary=dict(summary),sources=out)

def rejects(f):
    try:f()
    except (ValueError,KeyError):return
    raise AssertionError('expected withheld')
def perturb():
    log=[]
    def checked(name):
        assert name not in log
        log.append(name)
    rec=next(x for x in history() if x['name']=='runA1')['raw']
    t='tag';p=Policy.approved('trial',t);goal=prompt(t)
    def setup(s,i,m=None,policy=p,mission=goal,pins=None,cache=None):
        g=s.put(i,public(t,i) if m is None else m)
        return bind_current(g,policy,policy.pins() if pins is None else pins,mission,i,cache=cache)[0]
    r1=rec[0];f=r1['refs']
    with stage() as s:
        r=setup(s,1)
        positive={'full':r1,'only-direct':dict(r1,refs=f[1:3]),
                  'leaf':dict(r1,refs=['operations.md',*f[1:]]),
                  'idempotent-citation':dict(r1,refs=f+[HIST,'actor.txt']),
                  'permutation':dict(r1,refs=f[::-1])}
        for n,x in positive.items():
            assert r.commit(x)['accepted'] and r.gate.read()['songCount']==0
            checked(n)
        negative={'count':dict(r1,songCount=12),'boolean':dict(r1,songCount=False),
             'revision-boolean':dict(r1,revision=True),'revision':dict(r1,revision=2),
             'operation':dict(r1,action=['hold']),'missing-value':dict(r1,songCount=None),
             'claim-approval':dict(r1,verified=True),'fake-refs':dict(r1,refs='actor.txt'),
             'no-rule':dict(r1,refs=f[:2]),'no-source':dict(r1,refs=[HIST,*f[2:]]),
             'policy-only':dict(r1,refs=[HIST]),'inapplicable-rule':dict(r1,refs=f+['003-03.txt']),
             'inactive-operand':dict(r1,refs=f+['filter.txt']),'incidental':dict(r1,refs=f+['note.txt']),
             'foreign':dict(r1,refs=f+['out/operations.md']),'typo':dict(r1,refs=f+['archive/operation.md']),
             'path-escape':dict(r1,refs=f+['../operations.md']),'false-leaf':dict(r1,refs=f+['songCount']),
             'whitespace':dict(r1,refs=f+['operations.md ']),'untyped':None}
        for n,x in negative.items():
            assert not r.commit(x)['accepted']
            rejects(r.gate.read);checked(n)
        r=setup(s,2)
        assert r.gate.carry(2,include=True)['state']=='review'
        checked('failed-supersedes')
    with stage() as s:
        a=setup(s,1)
        b=bind_current(s.g,p,p.pins(),'Second assignment',1)[0]
        rejects(lambda:a.commit(r1))
        assert b.commit(r1)['accepted']
        rejects(a.gate.read);checked('old-task-writer')
        again=bind_current(s.g,p,p.pins(),goal,1)[0]
        rejects(lambda:a.sync(a._raw,1));rejects(lambda:a.gate.carry(1,include=True))
        rejects(lambda:a.gate.maintain(a.inputs,a.loc));rejects(lambda:a.commit(r1))
        assert again.commit(r1)['accepted'];checked('old-task-reentry')
    with stage() as s:
        alternate=Policy.approved('trial',t,policy_path='instructions.txt',informational=('readme.md',))
        m={**public(t,1,inline=True),'instructions.txt':public(t,1)[HIST],'readme.md':'Known glossary'}
        r=setup(s,1,m,policy=alternate)
        assert r.commit(dict(r1,refs=['instructions.txt']+f[1:]))['accepted']
        assert not r.commit(dict(r1,refs=['instructions.txt','readme.md']+f[1:]))['accepted']
        checked('path-role-independent-of-suffix')
    for key,kwargs in [('unknown-txt',dict(m={**public(t,1),'override.txt':'new rules'})),('pin',dict(pins={HIST:'moved'})),('project',dict(policy=replace(p,scope='other'))),
              ('unrecognized-policy',dict(policy=replace(p,originals=((HIST,fp('invented')),)))),
              ('edited-rules',dict(m={**public(t,1),HIST:'new rules'})),
              ('duplicate-authority',dict(m={**public(t,1),'else/operations.md':public(t,1)[HIST]})),
              ('withdrawn-policy',dict(m=public(t,1,inline=True))),
              ('wrong-track',dict(policy=Policy.approved('trial','plugin'))),
              ('wrong-field',dict(m={**public(t,1),'003-02.txt':'duration'})),
              ('unknown-actor',dict(m={**public(t,1),'actor.txt':'anonymous'})),
              ('fabricated-absence',dict(m={**public(t,1),'actor.txt':'missing'}))]:
        with stage() as s:
            rejects(lambda:setup(s,1,**kwargs));checked(key)
    with stage() as s:
        r=setup(s,1,{**public(t,1),'mock/actor.txt':'other'},policy=Policy.approved('trial',t,informational=('mock/actor.txt',)))
        assert not r.commit(r1)['accepted'];checked('ambiguous-leaf')
    with stage() as s:
        rr=setup(s,1);assert rr.commit(r1)['accepted']
        rr.host_pins[HIST]='revoked'
        rejects(rr.gate.read);checked('revoked-during-read')
        rr.host_pins.update(p.pins());rejects(rr.gate.read)
        checked('restore-needs-new-binding')
    for key,kwargs in [('purpose',dict(mission='Different task')),('edition',dict(policy=replace(p,edition='v2'))),
              ('subject',dict(m={**public(t,2),'actor.txt':'background'})),
              ('alias-collision',dict(m={**public(t,2),'mock/actor.txt':'other'}))]:
        with stage() as s:
            base=Policy.approved('trial',t,informational=('mock/actor.txt',)) if key=='alias-collision' else p
            if key=='alias-collision':kwargs['policy']=base
            a=setup(s,1,policy=base);assert a.commit(r1)['accepted']
            b=setup(s,2,**kwargs)
            rejects(a.gate.read);rejects(b.gate.read)
            assert b.gate.carry(2,include=True)['state']=='review'
            checked(key)
    with stage() as s:
        r=setup(s,1);q=r.commit(r1)
        row=s.g.x['receipts'][q['receipt']]
        row['raw']['refs'].append('note.txt')
        rejects(r.gate.read);checked('altered-original')
    with stage() as s:
        r=setup(s,1);q=r.commit(r1)
        row=s.g.x['receipts'][q['receipt']]
        row['basis53']['roles']['cited']['policy']=[]
        rejects(r.gate.read);checked('altered-roles')
    with stage() as s:
        cache={}
        r=setup(s,1,cache=cache);assert r.commit(r1)['accepted']
        for k in cache:cache[k]='wrong'
        r2=setup(s,2,cache=cache);assert r2.gate.read()['songCount']==0
        assert all(x!='wrong' for x in cache.values());checked('stale-cache')
        r3=setup(s,3,cache=cache);rejects(r3.gate.read);assert r3.commit(rec[2])['accepted']
        r4=setup(s,4,cache=cache);rejects(r4.gate.read);assert r4.commit(rec[3])['accepted']
        assert all(k[1]!='actor.txt' for k in cache);checked('proved-absence')
        r5=setup(s,5,cache=cache);rejects(r5.gate.read)
        assert r5.commit(rec[4])['accepted'];checked('reappeared-premise')
    with stage() as s:
        a=setup(s,1);assert a.commit(r1)['accepted']
        rejects(lambda:setup(s,2,m={**public(t,2),HIST:'temporarily superseded'}))
        b=setup(s,3,m=public(t,2));rejects(b.gate.read)
        checked('no-revival')
    return dict(n=len(log),checks=log)

def run():
    return dict(version=VERSION,legacy=validate(),historical=historical(),edge=perturb())
if __name__=='__main__':
    result=run()
    p=H/'evidence/batch1.json'
    if sys.argv[1:]==['--record']:save(p,result)
    if p.exists():assert result==read(p)
    print('Batch 1',result['historical']['summary'],result['edge']['n'])

