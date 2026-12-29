"""Simulated answers check the protocol; they do not stand in for model effectiveness."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe55 import *

def packet_size(p):return len(json.dumps(p,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def build(t,*,n=3):
    g=t.g;start(g,rules=[rule('report','allow',p=S)])
    g.write(W,TXT,uses=[use(A)])
    g.write(V,'新实验备用安排。')
    g.write(U,'校准时先查温度。')
    for i in range(3,n):g.write('work/extra'+str(i)+'.md','另一组附件编号'+str(i)+'。')
    g=t.next();g.publish(2,{A:'北线\n新读数 62%。\n',C:'另行公告：校准前要先测湿度。'},'核查全稿。')
    return g
def answer(p,status='keep'):
    anchor=next((k for k,v in p['evidence'].items() if v['kind']=='current'),'missing')
    return [dict(id=i['id'],status=status,cite=[anchor],reason='测试回执。') for i in p['items']]
def items(plan):return [i for p in plan['packets'] for i in p['items']]

def sweep():
    with series() as t:
        g=build(t)
        plan=g.prepare_review(S,since=1)
        insist(plan['complete'] and not plan['gaps'] and len(plan['packets'])==1,'small visible packet incomplete')
        p=plan['packets'][0];work=items(plan);index=plan['index']
        insist({x['path'] for x in work}=={W,V,U} and len(work)==4,'missed unlinked or uncovered text')
        insist({i['id'] for i in work}==set(index),'packet/target drift')
        insist(any(i.get('declared') and i['path']==W for i in work),'declared source missing')
        insist({i['kind'] for i in p['changes']}=={'modified','added','removed'},'missing change despite hit')
        insist(any(x['path']==C for x in p['evidence'].values()),'unlinked source missing')
        insist(all(k not in dumped(p) for k in ('alerted','answers','advice55')),'prior scores sent')
        insist(plan['stats']['packet_bytes']==packet_size(p)<plan['stats']['separate_bytes'],'shared size inconsistent')
        key=next(k for k,x in p['evidence'].items() if x['path']==A and x['kind']=='history')
        excerpt=g.review_excerpt(plan,key,lo=2,hi=2)
        insist(excerpt['text']=='检出率 73%。\n' and excerpt['stage']==1,'wrong old source')
        return dict(items=len(work),drafts=3,events=len(p['changes']),packet_bytes=packet_size(p))
def no_implicit():
    with series() as t:
        g=build(t);r0=g.review();txt=g.read(W)
        plan=g.prepare_review(S,since=1);p=plan['packets'][0];rows=answer(p)
        denied(lambda:g.record_review(plan,{p['id']:[rows[0],rows[0]]}),'duplicate')
        denied(lambda:g.record_review(plan,{'other':rows}),'wrong packet')
        q=deepcopy(plan);q['packets'][0]['items'][0]['text']='伪造证据'
        denied(lambda:g.record_review(q,{p['id']:rows}),'altered ticket')
        rows[0]['cite']=['fiction']
        rows[1]['status']='replace';rows[1]['cite']=rows[1]['cite']*2
        final=g.record_review(plan,{p['id']:rows[:-1]})
        insist(set(final['queues']['uncertain'])=={rows[i]['id'] for i in (0,1,3)},'wrong unresolved set')
        insist(len(final['queues']['keep'])==1,'valid individual result discarded')
        insist(final['unresolved'] and not final['authorizations'] and g.review()==r0 and g.read(W)==txt,'review acted on data')
        denied(lambda:g.record_review(plan,{}),'replayed')
        return dict(uncertain=3,advisory=1,authorized=0)
def stale():
    with series() as t:
        g=build(t);p=g.prepare_review(S,since=1)
        g.write(V,'另一稿修改。')
        denied(lambda:g.record_review(p,{}),'stale draft')
        p2=g.prepare_review(S,since=1)
        g=t.next();g.publish(3,DOCS,'已撤权。',access={A:[]})
        denied(lambda:g.record_review(p2,{}),'stale stage')
        denied(lambda:g.review_excerpt(p2,'e1'),'stale excerpt')
        p3=g.prepare_review(S)
        insist(not p3['complete'] and p3['gaps'],'withheld context complete')
        insist('新读数 62%' not in dumped(p3) and '北线' not in dumped(p3),'withdrawn source reused')
        return {'blocked_replays':3}
def budget():
    with series() as t:
        g=build(t,n=10)
        tiny=g.prepare_review(S,since=1,limit=50)
        insist(tiny['index'] and not tiny['packets'] and not tiny['complete'] and tiny['gaps'],'small limit silently dropped work')
        empty=g.record_review(tiny,{})
        insist(set(empty['queues']['uncertain'])==set(tiny['index']),'unsent item resolved')
        full=g.prepare_review(S,since=1)
        cap=full['stats']['packet_bytes']-1
        p=g.prepare_review(S,since=1,limit=cap)
        insist(len(p['packets'])>=2 and all(packet_size(z)<=cap for z in p['packets']),'batch size error')
        ids=[x['id'] for x in items(p)]
        insist(len(ids)==len(set(ids))==len(p['index']),'missing or duplicate item')
        first,second=p['packets'][:2]
        denied(lambda:g.record_review(p,{first['id']:answer(second)}),'wrong target from another packet')
        return {'unsent':len(empty['queues']['uncertain']),'bounded_packets':len(p['packets'])}
def orphan_support():
    with series() as t:
        g=t.g;start(g,rules=[rule('pause','deny',p=S)])
        g.write(W,TXT);g.add_support(W,use(A));plan=g.prepare_review(S)
        later=[x for x in items(plan) if x.get('later_support')]
        insist(any(x['text']==TXT.splitlines(True)[1] and x.get('constraint')=='deny' and not x.get('declared') for x in later),'missing post-hoc support/constraint on unannotated draft')
        p=plan['packets'][0]
        r=g.record_review(plan,{p['id']:answer(p)})
        insist(all(x['id'] in r['queues']['uncertain'] for x in later),'blocked action passed')
        return {'scope':'recovered','still_undeclared':True}
def repeated_version():
    with series() as t:
        g=t.g;start(g);g.write(W,TXT,uses=[use(A)])
        g=t.next();g.publish(2,{B:DOCS[B]},'撤回。')
        g=t.next();g.publish(3,DOCS,'同文重新公布。')
        p=g.prepare_review(S,since=1)['packets'][0]
        rm=next(e for e in p['changes'] if e['kind']=='removed')
        added=next(e for e in p['changes'] if e['kind']=='added')
        old=p['evidence'][rm['old']];new=p['evidence'][added['new']]
        insist(old['stage']==1 and new['stage']==3 and old['kind']=='history' and new['kind']=='current','withdrawn/reissued identical content lost dates '+str((old,new)))
        return [old['stage'],new['stage']]
def policy_only():
    with series() as t:
        g=t.g;start(g,rules=[rule('allow','allow',p=S)]);g.write(W,TXT,uses=[use(A)])
        g=t.next();g.publish(2,DOCS,'原文未变，但暂停本期发布。',rules=[rule('pause',p=S)])
        plan=g.prepare_review(S,since=1);p=plan['packets'][0]
        row=next(x for x in p['items'] if x.get('action'))
        insist(row['constraint']=='conflict' and '暂停' in p['task'],'rule-only change ignored')
        r=g.record_review(plan,{p['id']:answer(p)})
        insist(row['id'] in r['queues']['uncertain'],'conflict passed')
        return dict(changed_sources=0,conflict_not_approved=True)

CASES_SEM=[sweep,no_implicit,stale,budget,orphan_support,repeated_version,policy_only]
if __name__=='__main__':setup();stamp(CASES_SEM)
