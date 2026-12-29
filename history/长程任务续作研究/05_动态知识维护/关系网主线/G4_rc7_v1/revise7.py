"""Revision after a blocked sensitivity check. Recheck applicability, never change source facts."""
from score7 import *
PIN=H/'r1.lock.json'
def actionable(src,dst,ev):
    if not src['direct'] or dst['stop']:return ''
    s=src['text'];t=dst['text'];signals=set(ev)
    # Was an old clock used as a scheduler under a status that just changed?
    if signals&{'决定','撤销','开轮','授权','兑现'} and anyof('待办|待定|进行中|投票中|审核中|等待|暂缓|拟办|尚未|待审|暂不|候发',s):
        if anyof('截止|期限|至少|最早|最晚|届满|到期|逾期|限时|期满|延后|天内|小时内|时限',t) and not anyof('旧轮|上轮|历史|当时|原定|已于',t):
            return '是否仍需等待'
    # A clause can apply an invariant rule to a formerly active instance.
    if signals&{'范围','环境','修订','撤销','开轮','样本集合','统计底表'}:
        if anyof('判定|取值|配置|采样|参数|约束|前提|适用|条件|门槛|命令|要求|规则|组合',s) and anyof('因此|因而|由此|故而|据此|所以|这组|本组|该组|本批|该方案|本方案',t) and anyof('无法|不能|不应|可用|可以|不可|允许|失败|禁止|暂停|须|未通过|达标|放行',t):
            return '本次组合能否沿用'
    return ''
def revise(plan):
    z=deepcopy(plan)
    for e in z['arcs']:
        e['initial']=e['state']
        a,b=z['nodes'][e['src']],z['nodes'][e['dst']]
        reason=actionable(a,b,z['anchors'])
        if reason and reason not in e['used']:e['used'].append(reason)
        if reason or e['initial']=='追溯':
            e['state']='复核'
            e['purpose']=reason or '回查适用依据'
        else:e['purpose']=e['initial']
    return z
def infer(d,stored,n=None):
    r=relations6.infer(d,n)
    z=revise(compile_plan(d,r,stored));sel=apply(z,n)
    return dict(plan=z,selected=sel),r
def additional():
    passed=[]
    for s,t,v,w in [('审批中，暂缓','最晚应在七天内安排复核','决定',True),
        ('审批中，暂缓','最晚应在七天内安排复核','环境',False),
        ('暂缓','历史记录于12日到期','决定',False),('暂缓','许可于12日登记','决定',False),
        ('适用条件已改','据此该方案可用','范围',True),('配置已改','手册通则','环境',False),
        ('适用条件已改','据此该方案可用','拟推送',False),('样本门槛更新','所以本批未达标','统计底表',True)]:
        a={'direct':True,'text':s};b={'stop':'','text':t}
        assert bool(actionable(a,b,{v:[]}))==w
        assert not actionable(dict(a,direct=False),b,{v:[]}) and not actionable(a,dict(b,stop='有界'),{v:[]})
        passed.append([s,t,v,w])
    return passed
def rebuilt():
    parent=build();assert same(parent,read(LOCK))
    stage={};jobs={}
    for k in TRIALS+controls6.MATERIAL+(14,15):
        d,n=prior(k);j=len(n.trace);at=n.links_at(j)
        stored=archive(k)
        x,r=infer(d,stored,n);z,b=infer(d,stored)
        assert x==z and r==b and x['plan']==revise(parent['positions'][str(k)]['plan'])
        assert n.links_at(j)==at and n.links_at(len(n.trace))==dict(n.links)
        trace=n.trace[j:]
        assert all(e['after']['status']=='pending' for t in trace for e in t['patch'])
        if k in ORDERS:
            jobs[str(k)]={}
            for a in ['S','F','G']:
                h=job(d,r,x,a)
                assert same(h,job(d,b,z,a)) and h['selected']==sorted(h['selected'])
                if a in ('S','F') or k in (14,15):assert parent['jobs'][str(k)][a]['request']==h['request']
                jobs[str(k)][a]={y:w for y,w in h.items() if y!='prompt'}
        stage[str(k)]=dict(**x,trace=sha(fmt(trace)),size=len(fmt(trace).encode()),original=digest(run4.saved(k,'G')))
    return dict(files=sig(['r1.md','prediction.lock.json','scores.json','score7.py','revise7.py']),tests=parent['tests']+additional(),
          structured=parent['structured'],positions=stage,jobs=jobs)
def rating(q):
    assert same(q,read(PIN))
    data=score(q)
    tests=data['tests']
    tests['second']=not data['position']['second']['G']['miss'] and not data['position']['second']['G']['missing_unknown']
    x=data['direction']['marks']['total']
    tests['edge']=x['G']['miss']<=x['source']['miss'] and x['G']['extra']<x['source']['extra']
    tests['tests']=len(q['tests'])==56
    return data
if __name__=='__main__':
    q=rebuilt();put(PIN,q)
    z=rating(q);put(H/'r1.scores.json',z)
    print('pin',digest(PIN),'gates',z['tests'])
    for k in ('primary','second'):print(k,{a:z['position'][k][a] for a in ['S','F','rule','G']})
    print(z['direction']['marks']['total']['G'])
    for k,p in q['jobs'].items():print(k,len(p['G']['notes']),len(p['G']['skipped']),p['G']['request'][:7],count(p['G']['packet']))
