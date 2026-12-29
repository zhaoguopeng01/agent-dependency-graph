"""Development vocabulary for scoped change subscriptions. Never reads condition names, labels, case IDs or outputs.
Triggers concern need to check, not authority, permission or logical validity of natural language itself.
"""
from common5 import *
from directed5 import *
def has(p,t):return bool(re.search(p,t,re.I))
def facts(v):
    # Read only present evidence, separate a new document from quoted history.
    prev=v['历次旧委托'][-1]['任务'] if v['历次旧委托'] else ''
    now=v['当前任务'];obs=defaultdict(list)
    def add(tag,ident,s,i=0,end=None):
        if end is None:end=len(s)
        if end>i:obs[tag].append([ident,i,end,s[i:end]])
    def audience(x):return set(re.findall('【内部】|【对外】|仅供内部|仅限公开',x))
    if now!=prev:
        if audience(now)!=audience(prev):add('受众','TASK',now)
        if has('仅本|本次|这一次|当次|临时|日常|再次|重新|结束|恢复|预演|试样|分办',prev+now):add('范围','TASK',now)
        if has('撤回|不再|废止|改为|更正|替代|废除|纠正|修订|删除',now):add('修订','TASK',now)
    oldtexts={d['text'] for d in v['截至当前的原件'] if d['id'] not in v['本期新增']}
    for d in v['截至当前的原件']:
        if d['id'] not in v['本期新增'] or d['text'] in oldtexts:continue
        i=d['id'];s=d['text'];head,_,raw=s.partition('\n')
        if old.analyze(d)['low']:continue
        mail=' | ' in head
        subject=head.split(' | ')[-1]
        body=re.split(r'(?m)^\s*>|^-- |^On .+?wrote:',raw)[0] if mail else raw
        def mark(f):add(f,i,s,0,len(head))
        def locate(f,pat):
            match=re.search(pat,body,re.I)
            if match:add(f,i,s,len(head)+1+match.start(),len(head)+1+match.end())
        if mail:
            reply=has(r'^(?:re:|fwd?:)',subject)
            if not reply:
                for tag,pat in [('撤销',r'\[(?:cancel|withdraw)'),('决定',r'\[(result|decision)'),('开轮',r'^\[vote\]'),('分发',r'\[announc')]:
                    if has(pat,subject):mark(tag)
            locate('反馈',r'(?m)^\s*(?:[+-]\d|0[+-]?)\s*$|quorum|\bvote\b|\bpassed\b')
            locate('制品',r'staging|checksum|source release|artifacts?|repository')
            locate('验证',r'build checked|tested with|verified|testing')
            locate('问题',r'\bissues?\b|\bbug\b|\bfixed\b')
            locate('拟推送',r'\b(?:promote|publish|deploy|distribute)\b')
            locate('修订',r'\b(?:correction|errata|supersedes|retract)\b')
            continue
        if '本期指令' in head:continue
        for tag,pat in [('统计底表','数表|汇总表|数据表|测量结果'),('样本集合','原始日志核对|文件清单|样本清单|样本目录'),('登记','榜单|排行榜|登记册'),
                        ('门槛','资格规则|质量规则|准入规则'),('规范','手册|制度|用户规范'),('定义','工作指示|参数单|默认单')]:
            if has(pat,head):mark(tag)
        locate('计时','warmup|warm.up|timing|计时|开表')
        locate('样本集合','按完整文件|原始日志.*新增|新增.*原始日志')
        locate('修订','撤回|更正|替代|废除|纠正|撤销|改为')
        locate('环境','本批|运行环境|移植|升级')
    return dict(obs)
# Directed change channels. More than one upstream change may call for checking the same downstream use.
CHANNELS={
 '运行边界':[['范围'],['定义'],['环境'],['规范']],
 '阶段变化':[['开轮'],['撤销'],['决定']],
 '投票效力':[['阶段变化'],['反馈']],
 '兑现':[['投票效力'],['分发'],['拟推送']],
 '轮次条件':[['开轮'],['撤销']],
 '基底':[['统计底表'],['样本集合']],
 '资格':[['基底'],['门槛']],
 '数据用途':[['基底'],['受众','计时']],
 '制品核验':[['制品'],['开轮'],['决定','拟推送']],
}
def deps(text,scope,state,prior,refs):
    # Classify the type read by this old proposition. A generic mention in the scope
    # is not by itself a trigger. A combined proposition may read several channels.
    w=set()
    def when(key,pat):
        if has(pat,text):w.add(key)
    when('受众','公开材料|限定资料|仅限公开|对外周报|对外口径|可见范围')
    when('登记','当前登记|现行纪录|当前纪录|当前记录|榜单|排行')
    when('门槛',r'阈值|须提供|上限|须\s*[≤<>]|准入|显著性标准')
    when('统计底表','表值|质量表|数表|末次验证损失|检验|样本均值|质量汇总|值重合|表中|期表|前缀|按顺序|顺序相同|[0-9]+ 项数值')
    when('资格',r'表内|达标|显著|统计|准入|\bp\s*[=＝]')
    when('样本集合','日志|分组|摘要|内嵌源码|验证行|源码组|重跑')
    when('数据用途','独立重跑|运行身份|数值.*身份|证明.*身份|可作.*证明|日志分为|按源码.*分组')
    when('计时','计时|开表|预热|warmup|timing')
    when('运行边界','keep_rgb|subsampling|采样|编码|默认|参数|启用|本次|当次|版式|字形|规则恢复')
    when('规范','手册|兼容|抛出|错误')
    if has('试样|预演|临时|本次.*结束前|一次性',scope):w.add('范围')
    # Changes to the object or the round can affect historical or rejected instructions.
    when('轮次条件','投票|轮次|候选|原轮|新轮|原定|拟.*另开|发布|测试|阻塞|开放|小时|已解决|修复|遗留')
    when('投票效力','获批|通过|票数|投票阶段|发起投票|关票|届满|投票.*小时|批准')
    when('兑现','正式发布|公开发布|制品|已发布|公告|获取|暂缓|放行|分发|推送|推广')
    when('制品核验','校验|制品|源包|仓库|候选使用|候选标识|坐标|暂存.*使用|staging|checksum')
    when('问题','修复|未解决|解决了|取消原因|问题')
    when('验证','兼容|支持|版本要求|限制|运行环境|复现|构建|测试')
    if has('原轮|已取消|旧版|上版|原候选|前期',text+scope) and has('测试|届满|投票|撤销|阻塞|取消|问题|新一轮|修复',text):
        w.add('轮次条件')
    # Preserve immutable reports separately from applicability. Never promote a rejected proposition.
    if state=='仅历史':w&={'轮次条件','范围','门槛','规范'}
    if state=='已驳回' and has('原轮|旧版',text+scope):w&={'轮次条件','范围','门槛','规范'}
    if state!='待核' and has(r'须提供|须\s*[≤<>]|仅限本地|本期不授权|除来源号|无需外发',text):
        w&={'门槛','规范','受众'}
    if has('抛出',text) and not has('能否|本次|本批',text):w&={'规范','定义'}
    if refs and all(a=='RULE' for a in refs):w&={'受众','规范'}
    # Policies concerning a particular population still depend on their subject.
    if has('仅限|仅供|有效期|权限',text):w.add('规范')
    if not w and state=='待核':w.add('未分类')
    w.add('修订')
    return sorted(w)
def snapshot(v,cs):
    obs=facts(v);docs=evidence(v)
    for tag,rows in obs.items():
        for ident,l,r,text in rows:assert docs[ident][l:r]==text
    subscribers=[];raw=set(obs)
    for c in cs:
        refs=sorted({r['id'] for r in c['依据']})
        subscriptions=deps(c['仅指此条件'],c['适用范围'],c['状态'],None,refs)
        raw.update(subscriptions);subscribers.append(subscriptions)
    links={t:[g[:] for g in gs] for t,gs in CHANNELS.items()}
    for gs in links.values():
        for group in gs:raw.update(group)
    init={x:('off',['scan:visible:'+sha(fmt([v['本期新增'],v['当前任务']]))[:12]]) for x in sorted(raw-links.keys())}
    delta={x:('on',sorted({p[0] for p in obs[x]})) for x in sorted(obs)}
    if '未分类' in init and obs:delta['未分类']=('unknown',['TASK'])
    for i,(c,w) in enumerate(zip(cs,subscribers)):
        slot='read:'+str(i);source=sorted({r['id'] for r in c['依据']})
        init[slot]=('on' if source else 'unknown',source)
        links['review:'+str(i)]=[[slot,x] for x in w]
    return obs,subscribers,init,delta,links
def compute(v,cs,mode='graph',net=None,space='current',audit=False):
    obs,sub,init,delta,links=snapshot(v,cs)
    if mode=='graph':
        z=Branches(net if net is not None else Network('review','AB'),space,init,links)
        z.apply(delta)
        lookup=z.value
        if audit:
            assert z.n.links_at(len(z.n.trace))==dict(z.n.links)
            target=scan({**init,**delta},links)
            for k,s in target.items():assert s==lookup(k)
            for x in range(len(cs)):
                a=z.n.at(z.key('review:'+str(x)),z.ends[0]);assert a['value']=='off'
    elif mode=='scan':
        now=scan({**init,**delta},links);lookup=now.__getitem__
    else:raise ValueError(mode)
    def follow(x):
        if x in obs:return [x]
        if x not in links:return []
        return sorted(set(k for vals in links[x] if all(needs(lookup(y)) for y in vals) for a in vals for k in follow(a)))
    rows=[]
    for i,(c,w) in enumerate(zip(cs,sub)):
        status=lookup('review:'+str(i))
        using=[x for x in w if needs(lookup(x))]
        raw=sorted({s for x in using for s in follow(x)})
        rows.append(dict(key=c['事项'],channels=w,hit=using,events=raw,
                         refs=sorted({p[0] for k in raw for p in obs[k]}),state=status,review=needs(status)))
    result=dict(events=obs,rows=rows)
    return result,z if mode=='graph' else None
