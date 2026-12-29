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
