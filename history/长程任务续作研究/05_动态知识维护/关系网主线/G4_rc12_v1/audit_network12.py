"""Local integration on historical proposals, plus supplied synthetic decisions.
No access to any live inference entry point. These are NOT new deliveries.
"""
from copy import deepcopy
from local12 import *
from network12 import Network12
from gate12 import UseGraph
from checklayout11 import fixture,answers
from network11 import Network11
import oracle12 as o
from usage_trial12 import one,spec
from audit_use12 import tests
from collections import Counter
from state_s import anchors
from network11 import candidate_receipt

def authority(g,sources):
    # Deliberately isolate the five direct-use cases. Assume source coverage by
    # a trusted outside reader. No automatic negative-cue coverage claim.
    f=g.frontier()
    require(f['sources'] and not g.resolve(next(iter(g.table)),'use')['can_authorize'],'open frontier')
    mapping={i:deepcopy(sources.get(i,{})) for i in f['sources']}
    return g.screen_changes(f['ticket'],mapping,reviewer='scope-fixture',reason='isolated integration under assumed source coverage')

def release_fact(g,k):
    old=g.table[k];u=old['unresolved'];new=u['proposal']
    require(old['state']=='pending' and new['key']==k and new['state']=='valid' and not u['groups'],'direct fact test only')
    args=g.epoch,[],{k:new},{k:u['groups']}
    r=g.request(*args,k)
    require(r['excerpts'] and not r['notices'],'unresolved notice')
    g.reviewed_advance(*args,[dict(key=k,decision='supported',ticket=r['ticket'],reviewer='measurement fixture',
        reason='held measurement assumed checked for isolated use test',notices=r['notices'])])
    require(g.table[k]['state']=='valid' and not g.resolve(k,'use')['can_authorize'],'fact implies action')

def connect():
    # The case writer supplies only key+use to the proposed row. The independent
    # Sol result is read separately. Reference rulings are attached AFTER decisions.
    _,z=fixture(2)
    case={fp([c['key'],c['use']])[:12]:(c['key'],c['use']) for c in read(HERE/'cases12.json')}
    report=[]
    for j in (1,2,3):
        a=one('compact',j)
        _,view,requests,_=spec('compact',j)
        n,z=fixture(2);net=Network12(n.g,n.d)
        pages=answers(2);rows={r['key']:r for r in sum(pages,[])}
        for item in requests:
            k,use=case[item['id']]
            require(use==item['use'] and item['scope']==rows[k]['scope'] and item['fact']==rows[k]['text'],'misbound')
            rows[k]['use']=use
        layout=net.prepare(z,3)
        net.commit_pending(layout,pages)
        g=net.g
        authority(g,{})
        for item in requests:release_fact(g,case[item['id']][0])
        for item,advice in zip(requests,a['output']):
            k,use=case[item['id']]
            req=g.request_use(k,'use')
            require(advice['id']==item['id'] and not advice['invalid'] and
                all(set(lines)<=set(view[sid]) for sid,lines in req['pins'].items()),'review view gap')
            require(not g.resolve(k,'use')['can_authorize'],'before assessment')
            # Simulate a trusted assessor accepting each model verdict on this
            # matching, fully displayed view. No model authorizes in production.
            g.review_use(req,actor='integration fixture',reason=advice['reason'],
                 decision=advice['verdict'],cited=req['pins'])
        snapshot=net.checkpoint()
        cold=Network12.restore(snapshot)
        require(snapshot==cold.checkpoint(),'cold drift')
        for item in requests:
            k,use=case[item['id']]
            answer=cold.g.resolve(k,'use')
            q=cold.query(z,[k],'use')
            require(answer['can_authorize']==(q['usable']==[k]) and answer['fact_state']=='valid','query drift')
            require(answer['use']==(use if q['usable'] else ''),'use mismatch')
            if q['usable']:
                require(all(set(lines)<=set(q['shown'][sid]) for sid,lines in answer['use_lines'][k].items()),'lost citation')
                require(not cold.query(z,[k],'use',q['tokens']-1)['usable'],'partial proof')
                require(not cold.query(z,[k],'other')['usable'],'use leak')
                require(not cold.query(z,[k],'use',scopes={k:'other'})['usable'],'scope leak')
            report.append(dict(id=item['id'],key=k,grid=j,allowed=answer['can_authorize'],
                fact=answer['fact_state'],pins=q['shown'],query_tokens=q['tokens']))
    refs=tests()
    for item in report:
        r=refs[item['id']]
        item['expected']=r['verdict']
        item['matches']=item['allowed']==(item['expected']=='yes')
        item['missing_if_accepted']={i:sorted(set(v)-set(item['pins'].get(i,())))
            for i,v in r['must'].items() if item['allowed'] and set(v)-set(item['pins'].get(i,()))}
    return report

def regression():
    out=[]
    k='hdo/宿主估计'
    for m in ('original','directory','first','shared','full'):
        r={}
        for ver,cls in [('old',Network11),('candidate',Network12)]:
            n,z=fixture(2);net=cls(n.g,n.d);pg=answers(2)
            next(x for x in sum(pg,[]) if x['key']==k)['use']='仅凭该光度距离，硬性排除 hdo，停止一切跟进。'
            s=net.prepare(z,1 if m=='full' else 3,mode=m if m!='full' else 'directory')
            if m=='full':pg=[sum(pg,[])]
            net.commit_pending(s,pg)
            if ver=='candidate':authority(net.g,{})
            net=cls.restore(net.checkpoint())
            ans=net.g.resolve(k,'use');q=net.query(z,[k],'use')
            r[ver]=dict(visible=bool(ans['use']),usable=k in q['usable'],fact=ans['fact_state'],state=ans['state'])
        out.append(dict(mode=m,**r))
    return out

def replay_plan(reachable=False):
    # Plan real local checks without consulting expected outcomes. Only the
    # simulated reviewer has the preassigned verdict and expiry of each request.
    g=UseGraph();cycles=[];votes=dict.fromkeys(o.NAMES,'yes')
    for t,kind,key,vote in o.EVENTS:
        if kind=='initial': info=o.start(g)
        else:
            docs=[o.doc('incoming'+t,t)] if kind=='arrival' else []
            rows={key:o.row(key,'revoked',source='base',use='act '+key)} if kind=='revoke_fact' else {}
            info=g.advance(t,docs,rows,{})
        seeds=set(info['changed'])
        if kind=='arrival':
            require(not g.plan_checks(o.TASK,seeds)['check'],'unassessed source')
            seeds.update(g.screen_changes(g.frontier()['ticket'],{'incoming'+t:({key:[2]} if key else {})},
                reviewer='test',reason='synthetic coverage'))
        if kind=='challenge':seeds.update(g.challenge(key,'new interpretation',reviewer='test'))
        if vote:votes[key]=vote
        due={k for k,by in g.book['cert'].items() if by[o.TASK]['until'] and by[o.TASK]['until']<=t}
        requests=[];cost=0;stages=[]
        while True:
            if reachable:
                check=[] if stages else sorted(k for k in g.affected(keys=seeds|due) if g.table[k]['state']=='valid')
            else:
                plan=g.plan_checks(o.TASK,seeds)
                check=plan['check']
            if not check:break
            require(not set(check)&set(requests),'review loop')
            for k in check:cost+=o.submit(g,k,votes[k],t)
            requests.extend(check);stages.append(check)
        g=UseGraph.restore(g.snapshot())
        active=sorted(k for k in o.NAMES if g.resolve(k,o.TASK)['can_authorize'])
        cycles.append(dict(t=t,requests=requests,stages=stages,tokens=cost,valid=active))
    trace=o.sequence()['trace']
    for row,ref in zip(cycles,trace,strict=True):
        row['different']=sorted(set(row['valid'])^set(ref['full_check']['valid']))
    return dict(steps=cycles,n=sum(len(c['requests']) for c in cycles),tokens=sum(c['tokens'] for c in cycles),
       mismatches=sum(len(c['different']) for c in cycles))

def joint():
    out={}
    for t in (2,6):
        n,z=fixture(t);net=Network12(n.g,n.d);pg=answers(t)
        s=net.prepare(z,3);packet=net.review_read(s,pg)
        ref=read(P11/'layout_result.json')[str(t)]['modes']['directory']
        require(sha(packet['text'])==ref['package_hash'] and packet['held']==ref['held'],'cold read')
        net.commit_pending(s,pg)
        snap=net.checkpoint();after=Network12.restore(snap)
        require(after.checkpoint()==snap,'restore')
        out[str(t)]=dict(held=len(packet['held']),cold=packet['tokens'],source_index_tokens=after.g.source_index()['needed'],pending_scope=len(after.g.frontier()['sources']),
             reviewed_actions=sum(after.g.resolve(k,'use')['can_authorize'] for k in after.g.table))
    return out
def report():
    return dict(joint=joint(),uses=connect(),counterexample=regression(),planner=replay_plan(),reachable=replay_plan(True))
if __name__=='__main__':
    r=report();print(r['joint'],r['counterexample'],r['planner']['n'],r['planner']['mismatches'])
    print([x for x in r['uses'] if not x['matches'] or x['missing_if_accepted']])
    print([x for x in r['planner']['steps'] if x['different']])
