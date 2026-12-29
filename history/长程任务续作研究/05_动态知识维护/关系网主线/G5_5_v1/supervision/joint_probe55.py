"""Negative and differential probes for the G55 writer, review and current receipt."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from final_probe55 import *

def compose_boundaries():
    with series() as t:
        g=t.g;start(g)
        count=[]
        def writer(packet):
            count.append(deepcopy(packet));packet['files'][B]='外部注入'
            return dict(text=TXT,uses=[use(A)])
        result=g.compose(W,S,writer,sources=[A,B])
        insist(set(count[0])=={'files','task'} and count[0]['files']==DOCS,'writer packet extra or missing')
        insist(not result['authorizations'] and result['input_bytes']==packet_size(count[0]),'incorrect composition result')
        info=g.inspect(W,purpose=S)
        insist(len(info['uses'])==1 and info['uses'][0]['origins'][0]['path']==A and
               info['uses'][0]['origins'][0]['read'] and not info['uses'][0]['confirmed'],'wrong writer adoption')
        insist(g.read(B)==DOCS[B],'writer changed authority')
        for bad in [use(B),use(A,purpose=P),use(A,stage=0),use(A,hi=10),
                   {**use(A),'confirmed':True}]:
            denied(lambda:g.compose(W,S,lambda p:dict(text='另一稿\n公开\n',uses=[bad]),sources=[A]),'undeclared or unauthorized source')
            insist(g.read(W)==TXT,'refused response changed draft')
        denied(lambda:g.compose(V,S,writer,sources=[A,A]),'duplicate')
        denied(lambda:g.compose(V,S,writer,sources=[C]),'absent')
        insist(len(count)==1,'unseen files passed to writer')
        g.compose(U,S,lambda p:dict(text='外来材料。',uses=[]),sources=[])
        insist(not g.inspect(U)['uses'],'undocumented draft acquired evidence')
        nonauth(g)
        return {'success':2,'rejected':7}
def compose_expired():
    with series() as t:
        g=t.g;start(g);g.write(W,TXT)
        def writer(packet):
            g.write(V,'另有要求。')
            return dict(text='新草案\n逻辑沿用。',uses=[use(A)])
        denied(lambda:g.compose(W,S,writer,sources=[A]),'target context changed')
        insist(g.read(W)==TXT,'writer callback replaced old draft')
        return {'expired_packet_rejected':True}

def axis_fixture(t):
    g=t.g;start(g)
    for i in range(7):g.write('work/item'+str(i)+'.md','操作对象 '+str(i)+'。')
    g=t.next();g.publish(2,{A:DOCS[A].replace('73','75'),B:DOCS[B],C:'本次新增公告。'},'复核各用途。')
    plan=g.prepare_review(S,since=1)
    p=plan['packets'][0]
    ks={(v['path'],v['kind']):k for k,v in p['evidence'].items()}
    a,b,c=ks[A,'current'],ks[B,'current'],ks[C,'current']
    old=ks[A,'history']
    return g,plan,p,[x['id'] for x in p['items']],(a,b,c,old)
def joint_axes():
    with series() as t:
        g,plan,p,i,(a,b,c,old)=axis_fixture(t)
        statuses=['keep','keep','keep','replace','change','keep','keep']
        modes=['stable','refreshed','rule','replace',None,None,'uncertain']
        requests=[]
        def reviewer(prompt,payload):
            requests.append((prompt,deepcopy(payload)))
            out=[]
            for idx,status,mode in zip(i,statuses,modes,strict=True):
                row=dict(id=idx,status=status,cite=[a,b] if status=='replace' else [a],reason='独立模拟回执。')
                if mode:row['basis']=dict(mode=mode,cite=[a,b],reason='主项改变，备用继续。')
                out.append(row)
            return out
        before=g.review()
        result=g.review_with(S,reviewer,since=1)
        insist(requests[0][1]==p and len(requests)==1,'joint review packet mismatch')
        q=result['queues']
        insist(q['basis_change']==[i[2],i[3]] and q['refresh_only']==[i[1]] and q['change']==[i[4]],'basis/decision conflated '+str(q))
        insist(q['basis_open']==[i[5],i[6]] and q['review']==i[2:],'missing evidence axis silently resolved')
        insist(g.review()==before and result['unresolved'] and not result['authorizations'],'review closed existing work')
        insist(g.current_advice(S,since=1)==result and g.current_advice(S,since=0) is None,'wrong reuse span')
        return q

def independent_axes():
    with series() as t:
        g,plan,p,i,(a,b,c,old)=axis_fixture(t)
        inputs=[]
        def action(prompt,packet):
            packet['task']='mutated previous request'
            inputs.append('action')
            return [dict(id=idx,status=('change' if idx==i[0] else 'keep'),cite=[a],reason='DO_NOT_SHARE_THIS') for idx in i]
        def basis(prompt,packet):
            insist(all(x not in dumped(packet) for x in ['DO_NOT_SHARE_THIS','mutated previous request']),'prior answer/modified task carried over')
            insist([z['id'] for z in packet['items']]==i[1:],'basis checker should receive only unchanged actions')
            inputs.append('basis')
            return {k:dict(mode='stable') for k in i[1:-1]}
        result=g.review_with(S,action,since=1,basis_reviewer=basis)
        insist(inputs==['action','basis'] and result['queues']['change']==[i[0]] and result['queues']['uncertain']==[i[-1]],'joint and two-expert receipt mismatch')
        return {'callbacks':inputs,'recorded_requests':result['requests'],'reply_bytes':result['reply_bytes']}

def wrong_replacement():
    with series() as t:
        g,plan,p,i,(a,b,c,old)=axis_fixture(t)
        def row(idx,st,ks,mode,links):
            return dict(id=idx,status=st,cite=ks,reason='模拟复核',basis=dict(mode=mode,cite=links,reason='模拟依据'))
        rows=[row(i[0],'replace',[a,old],'replace',[a,old]),
              row(i[1],'keep',[a],'replace',[a,b]),
              row(i[2],'replace',[a,b],'rule',[a,b]),
              row(i[3],'replace',[a,b],'replace',[a,old]),
              row(i[4],'keep',[b],'rule',[b]),
              row(i[5],'change',[old],'changed',[a]),
              row(i[6],'replace',[a,b],'replace',[a,b])]
        r=g.record_review(plan,{p['id']:rows})
        insist(r['queues']['uncertain']==i[:-1] and r['queues']['replace']==i[-1:],'invalid replacement escaped '+str(r['queues']))
        return {'refused':6,'valid':1}

def after_hit():
    with series() as t:
        g=t.g
        start(g,rules=[rule('allow','allow',p=S)])
        g.compose(W,S,lambda p:dict(text=TXT,uses=[use(A)]),sources=[A])
        g.write(V,'下游\n据此请款。',uses=[use(W)])
        g.write(U,'提前联系场地准备校准。')
        g=t.next();g.publish(2,{**DOCS,A:DOCS[A].replace('73','62'),C:'校准须先审核。'},'复核所有动作。')
        g0=g.review()
        insist({W,V}<=set(g0['candidates']) and U not in g0['candidates'],'did not exercise partial hit')
        p=g.prepare_review(S,since=1)
        insist(set(x['path'] for x in p['index'].values())=={W,V,U},'unconnected case missed after positive hit')
        insist(any(x['path']==C for x in p['packets'][0]['evidence'].values()),'new notice absent')
        g.record_review(p,{})
        insist(g.current_advice(S,since=1),'receipt absent')
        g.add_support(U,use(B,first=1,last=1))
        insist(g.current_advice(S,since=1) is None,'prior advice reused after newly recorded support')
        nonauth(g)
        return {'explicit_candidates':2,'reviewed':3,'retired_after_supplement':True}
def read_long():
    with series() as t:
        g=t.g;start(g,{A:'上文\n'+'另行公示。'*2800+'行末\n',B:'另一份原件。'})
        g.write(W,TXT,uses=[use(A)])
        p=g.prepare_review(S,limit=850)
        insist(p['omitted'] and p['gaps'] and not p['complete'],'unsupported budget not explicit')
        k=next(iter(next(iter(p['omitted'].values()))))
        r=g.review_excerpt(p,k,lo=2,hi=2)
        insist(len(r['text'].encode())>8192 and r['text'].endswith('行末\n'),'large excerpt truncated')
        old=g.record_review(p,{x['id']:answer(x) for x in p['packets']})
        insist(set(old['queues']['uncertain'])==set(p['index']),'partial package treated as assessed')
        good=g.prepare_review(S,limit=64000)
        insist(good['complete'] and not good['gaps'] and not g.current_advice(S,limit=64000),'large reissue failed')
        return {'body_bytes':len(r['text'].encode()),'complete_after_reissue':True}
CASES_JOINT=[compose_boundaries,compose_expired,joint_axes,independent_axes,wrong_replacement,after_hit,read_long]
if __name__=='__main__':setup();stamp(CASES_JOINT)
