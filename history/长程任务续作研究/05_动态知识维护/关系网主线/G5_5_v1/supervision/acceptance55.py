"""Supervision at the public G55 entry; all reviewer/author replies here are fixtures."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from joint_probe55 import *

def default_cost():
    with series() as t:
        g,plan,p,ids,(a,b,c,old)=axis_fixture(t)
        receipts=[]
        def reader(prompt,payload):
            if not receipts:
                rows=[dict(id=k,status=('change' if k==ids[0] else 'keep'),cite=[a],reason='DECISION_PRIVATE') for k in ids]
            else:
                insist('DECISION_PRIVATE' not in dumped(payload),'private decision leaked')
                insist([x['id'] for x in payload['items']]==ids[1:],'wrong scope for subsequent assessment')
                rows={k:{'mode':'stable'} for k in ids[1:]}
            receipts.append((packet_size(payload),len(prompt.encode()),packet_size(rows)))
            return rows
        run=g.assess(S,reader,since=1)
        count=[(r['packet_bytes'],r['prompt_bytes'],r['response_bytes']) for r in run['steps']]
        insist(count==receipts and run['requests']==2 and run['batches']==1,'actual call counts mismatch')
        insist(run['input_bytes']==sum(a+b for a,b,c in receipts) and run['reply_bytes']==sum(c for a,b,c in receipts),'incorrect accounting')
        insist(g.current_advice(S,since=1)==run,'inconsistent persisted reply')
        insist(run['queues']['review']==ids[:1] and not run['authorizations'] and run['unresolved'],'unexpected action')
        return dict(steps=[s['role'] for s in run['steps']],input_bytes=run['input_bytes'],reply_bytes=run['reply_bytes'])
def default_no_second():
    with series() as t:
        g,plan,p,ids,(a,b,c,old)=axis_fixture(t)
        calls=[]
        def change(prompt,payload):
            calls.append(1)
            return [dict(id=k,status='change',cite=[a],reason='须重新核查。') for k in ids]
        r=g.assess(S,change,since=1)
        insist(len(calls)==1==r['requests'] and r['queues']['change']==ids,'all change triggered empty review')
        return {'requests':1,'unchanged_items':0}
def stale_mid_review():
    with series() as t:
        g,plan,p,ids,(a,b,c,old)=axis_fixture(t)
        calls=[]
        def first(prompt,payload):
            calls.append('action')
            g.write('work/item4.md','新稿。')
            return [dict(id=k,status='keep',cite=[b],reason='尚未变化。') for k in ids]
        def second(*args):
            calls.append('basis')
            return {}
        denied(lambda:g.assess(S,first,basis_reviewer=second,since=1),'late opinion after author changed target')
        insist(calls==['action'] and not g.current_advice(S,since=1),'stale question reached second reviewer')
        return 'stopped before second assessment'
def disclosed_receipts():
    with series() as t:
        g=t.g;g.publish(1,METRICS,'确认。')
        op(g,X);op(g,Y)
        g=t.next();g.publish(2,METRICS,'收回第二来源。',access={Y:[]})
        denied(lambda:g.inspect(W,purpose=P),'current hidden receipt')
        denied(lambda:g.inspect(W,stage=1,purpose=P),'historical hidden receipt')
        for k in (1,2):denied(lambda:g.visible_read(W,P,stage=k),'revoked value')
        p=g.prepare_review(P)
        insist(p['gaps'] and not p['complete'] and not any(x in dumped(p) for x in ('Ready','primary,hidden,79',Y)),'hidden calculation visible')
        insist(X in g.materials(P)['sources'] and Z in g.materials(P)['sources'],'independent sources also suppressed')
        return dict(previous_and_carried=True,unaffected_sources=2)
def writer_recovery():
    with series() as t:
        g=t.g
        public={'inputs/report.md':'刊号\n数据 A。','inputs/method.md':'单独\n数据 B。'}
        a,b=public.keys();private='inputs/exclusive.md'
        docs={**public,private:'个人材料。'}
        start(g,docs,access={private:[S],W:[P],V:[P]})
        g.read(private,purpose=S)
        for target,source in [(W,a),(V,b)]:
            g.compose(target,P,lambda p:dict(text='摘要\n'+p['files'][source].splitlines()[1],uses=[use(source,purpose=P)]),sources=[source])
        g=t.next();g.publish(2,docs,'继续。')
        for target,source in [(W,a),(V,b)]:
            x=g.inspect(target,stage=1,purpose=P)
            insist([z['path'] for z in x['reads']]==[source],'author mixed up after restart')
            insist(x['uses'][0]['origins'][0]['path']==source and g.visible_read(target,P),'persisted binding missing')
        denied(lambda:g.compose(U,P,lambda p:dict(text='试稿',uses=[]),sources=[private]),'invisible source included')
        return {'independent_writers':2,'correct_after_restart':2}
def purpose_split():
    with series() as t:
        g=t.g
        start(g,rules=[rule('public'),rule('internal','allow',p=S)])
        g.write(W,TXT,uses=[use(A,purpose=S),use(B,purpose=P)])
        statuses={}
        for purpose,origin in [(P,B),(S,A)]:
            p=g.prepare_review(purpose);packet=p['packets'][0];rows=answer(packet)
            for r in rows:r['basis']=dict(mode='stable')
            item=next(x for x in packet['items'] if 'declared' in x)
            insist(len(item['declared'])==1 and item['declared'][0]['path']==origin,'cross-purpose author declaration')
            r=g.record_review(p,{packet['id']:rows})
            statuses[purpose]=r['items'][item['id']]['status']
            insist(g.current_advice(purpose)==r and not r['authorizations'],'unauthorized scope')
        insist(statuses=={P:'uncertain',S:'keep'},'independent use suppressed or condition ignored')
        return statuses
CASES_MORE=[default_cost,default_no_second,stale_mid_review,disclosed_receipts,writer_recovery,purpose_split]
if __name__=='__main__':setup();stamp(CASES_MORE)
