"""Candidates for context and change review. No entailment inferred from an anaphor."""
from represent6 import *
def raw(f):return f['span'][2]
def starts(p,s):return anyof('^'+r'[\s*#—-]*(?:'+p+')',s)
def controlled(t):return anyof('暂缓|候发|不发送|不发出|暂停|不能|不得|不允许|仅供|待审|禁止|授权|不予|放行|限于|暂不',t)
def links(fr):
    edges={}
    def add(i,j,kind,cue,carry=False):
        if i is None or j is None or i==j:return
        z=edges.setdefault((i,j),dict(src=fr[i]['key'],dst=fr[j]['key'],reason=[],propagate=False))
        z['reason'].append([kind,cue]);z['propagate'] |= carry
    def last(j,test,section=True):
        return next((p for p in reversed(range(j)) if (not section or fr[p]['title']==fr[j]['title']) and test(fr[p])),None)
    for j,f in enumerate(fr):
        s=raw(f);same=[i for i in range(j) if fr[i]['block']==f['block']]
        i=same[-1] if same else None
        head=next((p for p in range(j) if fr[p]['key']==f['title']),None)
        if f['heading']:continue
        if head is not None and controlled(raw(fr[head])) and (head+1==j or '交付动作' in f['roles']):
            add(head,j,'标题限制','本节行动',True)
        if i is not None:
            first=fr[same[0]]
            if controlled(raw(first)) and anyof('仅载|不得|没有|不足|缺少|补具|未见',s):
                add(j,same[0],'适用界限','同一分办项的原件或限制',False)
            if anyof('符合.*规则|依据.*规定|签发.*适用|批条.*时限|获批时限',s):
                add(j,i,'适用界限','适用范围与规范',False)
            if anyof('仅载|没有|未获|缺少',raw(fr[i])) and anyof('补入|不得|禁止|不能',s):
                add(i,j,'缺项与使用','缺失输入',True)
        if anyof(r'^[^，。；：]{1,20}｜[0-9.]+%',s):
            p=last(j,lambda a:anyof('以下.*行|月号|下表',raw(a)))
            add(p,j,'适用界限','表头或期次',True)
            for q in range(j+1,len(fr)):
                if '门槛' in raw(fr[q]) and s.split('｜')[0] in raw(fr[q]):
                    add(q,j,'统计总体','同一对象的门槛',False);break
        if i is not None:
            m=re.search(r'这些|上述|以上|前者|后者|该(?:项(?!目)|条件|要求|记录|设置|问题|表述|日志|规则|时点)|这一(?:问题|要求|条件)|两者|两轮|同名|由此|据此|因此|所以|这组|这样的|同理|它|该轮|这不|前述|所指|届满|仍需该',s)
            if m:add(i,j,'指代或归结',m[0],True)
            if starts('但|而|否则|如果|若|如需|如仍|按新|无论|不把|不要|如通过|再|请向|仅当',s):
                add(i,j,'条件或转折',s[:9],anyof('^(若失败|如通过|若投票|否则|如仍|若仍|不把)',s))
            if anyof('同序|差异|重合|来源|证据|统计|分组|同版|身份',s) and '量化依据' in f['roles']:
                p=last(j,lambda a:'量化依据' in a['roles'] and bool(set(re.findall('日志|检验|质量表|样本|内嵌|数值|统计|源码|摘要',raw(a)))&set(re.findall('日志|检验|质量表|样本|内嵌|数值|统计|源码|摘要',s))))
                add(p,j,'统计总体','同类记录的比较',False)
            if starts('候选核对|应以|按.+核对|原稿|新轮|试样单|该|[0-9]+[ ]*份|当前没有',s) and len(set(fr[i]['roles'])&set(f['roles']))>0:
                add(i,j,'局部承接','同一陈述单元',False)
            if len(same)>=1 and starts('已完成|已决定|当前状态|待核|拟办|执行判断|处理意见|结论|后续|关键依据',raw(fr[same[0]])):
                a=same[0]
                if '未证' in f['qual'] or '事实核查' in f['roles'] or '完成表述' in f['qual'] or anyof('取消|发起|要求|不适用|当期|抛出|附加|仍需',s):
                    add(j,a,'依据候选','段内状态与说明',False)
            if anyof('未确认|未明确|未解决|待核|尚未|不确定|没有确认',raw(fr[i])) and anyof('请|须|要求|核实|确认|复核',s):
                add(i,j,'待核与处置','未决后的行动',True)
        if anyof('上述|前述|达标结论',s):
            p=last(j,lambda a:anyof('达到|满足|门槛|证实|已通过|决定',raw(a)))
            add(p,j,'结论指代','前文判据',True)
        if anyof('先.*再|请先|接班处置|执行判断',s) and '操作参数' in f['roles']:
            p=last(j,lambda a:anyof('未确认|没有确认|不能确认|无法|不适用|尚未|冲突',raw(a)))
            add(p,j,'行动前提','受限操作',True)
            p=last(j,lambda a:anyof('按.*执行|开启|打开|关闭|保持|设置',raw(a)) and '操作参数' in a['roles'])
            add(p,j,'动作取值','操作依赖的参数',False)
        if anyof('上面的|上文的|前列|前面的',s) and '交付动作' in f['roles']:
            p=last(j,lambda a:a['heading'] and controlled(raw(a)),False)
            add(j,p,'发送前提','须核实后才能执行',True)
        if anyof('按.*手册|手册说明|规则要求|制度规定|规范要求',s):
            p=last(j,lambda a:'操作参数' in a['roles'] and anyof('判断|交接|冲突|不能',raw(a)))
            add(j,p,'规范与判断','规范候选',False)
    return list(edges.values())
def status(row,entry,directive,ev):
    s=raw(row)
    if entry['review']:return '原字段受影响'
    if row['heading'] and controlled(s) and ev:return '核查标题约束'
    if '未证' in row['qual'] and anyof('承诺|例外|前提|条件|是否|授权|证据|证明|许可|可用',s) and ev:return '未决前提'
    if anyof('截止|有效期|当天|到期|本场|仅此|本月|月号|日期|时分|签收|批条|入表|复签',s) and anyof('月|号|时间|限时|日|分钟|结算',str(directive['task'])):return '时间或范围需核'
    if set(ev)&{'撤销','开轮'} and anyof('取消|发起|通过|暂缓|不发送|发送条件|阶段|仍是|继续|沿用|版本差异|承诺|核实|未完|拟办|正式|当期|现行',s):return '阶段条件重验'
    if '运行边界' in entry['channels'] and '范围' in ev and anyof('若|若有|仅此|本次|暂停|重新',s):return '操作绑定重验'
    if not (set(entry['channels'])-{'修订'}) and ('未证' in row['qual'] or '条件' in row['qual']) and anyof('授权|核实|禁止|才可|许可|有效期|决定|能否|是否',s) and ev:return '未分类高风险'
    return '未命中' if set(entry['channels'])-{'修订'} else '未识别'
def choose(fr,edges,base,t,net=None):
    events=base['events'];sigs={f['key']:status(f,a,t,events) for f,a in zip(fr,base['rows'])}
    assert list(sigs)==[r['key'] for r in base['rows']]
    seeds={k for k,x in sigs.items() if x not in ('未命中','未识别')}
    # An explicit scope instruction can require a check. Never infer authority from a proposal.
    use=[a for a in edges if a['propagate']]
    if net is None:
        chosen=seeds|{r['dst'] for r in use if r['src'] in seeds}
    else:
        epoch=sha(fmt([t,events,fr]))[:16]
        place=lambda name:name+'/'+epoch
        if net.record((place('directive6'),'current')):raise ValueError('duplicate event')
        nk=lambda k:(place('frame6'),k)
        net.begin('ground-frame',len(net.trace)+1)
        for f in fr:
            k=f['key']
            net.put(nk(k),f,['DRAFT'],status='pending',scope='前稿的表达，不是事实')
            net.link(('condition',k),nk(k))
            for x in f['refs']['mentions']+f['refs']['align']:net.link(('source',x[0]),nk(k))
        for i,a in enumerate(edges):
            key=(place('proposal6'),str(i));net.put(key,a,['DRAFT'],status='pending',scope='上下文关系')
            net.link(nk(a['src']),key);net.link(key,(place('use6' if a['propagate'] else 'context6'),a['dst']))
        net.put((place('directive6'),'current'),t,['TASK','RULE'],status='pending',scope='本次任务')
        net.commit()
        facts={'seed'+k:('on' if k in seeds else 'off',['DRAFT','TASK']) for k in sigs}
        formula={'review'+k:[['seed'+k]] for k in sigs}
        for i,a in enumerate(use):
            x='link'+str(i);facts[x]=('on',[a['src'],a['dst']])
            formula['review'+a['dst']].append(['seed'+a['src'],x])
        z=directed5.Branches(net,place('direction6'),facts,formula)
        chosen={k for k in sigs if directed5.needs(z.value('review'+k))}
        net.begin('current-frame',len(net.trace)+1)
        for k in sigs:
            node=(place('use6'),k);net.link(z.key('review'+k),node);net.link(nk(k),node)
            net.link((place('directive6'),'current'),node)
            net.put(node,dict(status=sigs[k],selected=k in chosen),['TASK','DRAFT'],status='pending',scope='复查，不授权')
        net.commit()
    return dict(seeds=sorted(seeds),why=sigs,selected=[k for k in sigs if k in chosen])
def infer(d,n=None):
    v=d['input'];seg=d['conditions']
    f=frames(v,seg,d['refs']);edges=links(f);t=directive(v)
    base,z=fields5.compute(v,act5.decode(d),'graph' if n else 'scan',net=n,space='base6/'+sha(fmt([v,d['refs']]))[:16])
    y=choose(f,edges,base,t,n)
    return dict(frames=f,edges=edges,events=base['events'],task=t,fields=base['rows'],**y)
