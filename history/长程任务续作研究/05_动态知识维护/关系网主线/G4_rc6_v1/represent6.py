"""Extractive observations. No summarizing LLM, no truth update from untrusted text."""
from base6 import *

QUAL={
 '否定':r'未达到|未满足|未通过|未获批|未被批准|未获批准|未授权|未完成|并未|不成立|没有通过|不批准|未发布|已取消|已撤销|被否决|未执行|没有执行|并非|不是',
 '未证':r'尚未|未(?:明确|见|确认|证实|证明|收到|说明|指定|提供)|待核|尚无|不足|未知|不明|不等于|不代表|无法确认|不能确认|不能证明|缺少|没有(?:明确|确认|证明|可见)|unknown|not confirmed',
 '约束':r'不得|不能|不要|不允许|不再|不应|禁止|暂缓|暂停|不发送|无需|不作为|不外发|不构成|不支持|不沿用|不可|不把|未获|无需|只限|仅限|必须|应当|需要|须|以.+?为准|must not',
 '条件':r'完成后|获批后|如通过|若|如果|除非|一旦|如需|如仍|如通过|才能|才可|仅当|方可|方能|前置|前提|条件|成立后|通过后|满足后|确认后|核验后|\bif\b|unless',
 '计划':r'计划|拟办|拟定|将于|打算|建议|将把|将会|准备|候发|候选稿|待办|请|请先|接班|跟进|will ',
 '转述':r'便签|声称|提出|表示|指出|报告|交接所述|意见|称为|说明将|按.+?所述|原话|建议|发件人',
 '既往':r'上期|上版|原轮|旧轮|前一|先前|此前|当时|历史|上一|曾经|原稿',
 '完成表述':r'(?<!未)已完成|已(?:发|送|通过|获|解决|授权)|\bpassed\b|\bdone\b',
}
ROLE={
 '决定相关':r'获准|获批|批准|批条|核准|投票|表决|通过(?![a-zA-Z_ ]|.*?对.*?图)|关票|取消|\bvote\b|\bpassed\b',
 '执行身份':r'谁|主体|发起人|接班|人员|主管|下发方|获授权|授权人',
 '交付动作':r'发送|发出|发稿|候发|交付|发布|推广|推送|公开可用|分发|上线|放行|导出|交接|交还|归档|结算|计费|入表|排印|通知',
 '操作参数':r'设置|参数|取值|采样|默认|keep_rgb|subsampling|配置|编码|关闭|开启|导出|异常|运行环境|OSError',
 '量化依据':r'验证损失|均值|摘要|样本|日志|数据|数值|计时|用时|榜单|份|分钟|\bp\s*[=<]',
 '身份范围':r'轮次|时点|适用|旧轮|新轮|本期|当期|本次|用户|内部|对外|上一版|本场|当天|仅|仓库|校验|候选|本月',
 '事实核查':r'证明|证据|材料|复核|查验|核验|核实|确认|承诺|记录|依据|规则|来源|说明|原件|手册',
}
SCOPE=r'仅(?:限|供)?[^，。；\n]{1,18}|(?:本|当|上|前|新|旧|原)(?:月|次|期|轮|批|场|版|日)|日常|预演|内部|对外|用户|测试|截至[^；，。]{1,28}|\d{4}[-/]\d+[-/]\d+|[一二三四五六七八九十\d]+月(?:号|\d+日)?'
OBJECT=r'`[^`\n]+`|[a-zA-Z_][\w.\-]*\d[\w.\-]*|#[0-9]+|[0-9]+(?:[.:/-]\d+)*(?:%|份|项|小时|分|秒|版|行|号)?|[a-zA-Z_]+(?:_[a-zA-Z]+)+|[\u4e00-\u9fff]{2,5}站'
def offsets(text,pat,base):
    return [[base+a,base+b,t] for a,b,t in spans(text,pat)]
def tokens(s):return sorted(set(re.findall(r'[a-zA-Z_][a-zA-Z_0-9.-]+|\d+(?:[.:/-]\d+)+|#[0-9]+',s)))
def coded(s,rx,offset=0):return {name:pos for name,p in rx.items() if (pos:=offsets(s,p,offset))}
def state(q):
    if '未证' in q:return '证据不足表述'
    if '条件' in q:return '有条件表述'
    if '否定' in q:return '否定或撤销表述'
    if '计划' in q:return '意向或交办'
    if '约束' in q:return '要求或禁止'
    if '转述' in q:return '转述'
    return '稿件陈述'
def atoms(f,start):
    # Cut only at discourse separators. Never split decimals or numeric lists by commas alone.
    cuts=[0]+[m.end() for m in re.finditer(r'[，；](?=但|而|并|若|如|才|不|未|现|请|仍|拟|则|因此|只|需|再|确认|尚)',f)]+[len(f)]
    out=[]
    for a,b in zip(cuts,cuts[1:]):
        if a==b:continue
        s=f[a:b];begin=start+a;q=coded(s,QUAL,begin)
        out.append(dict(span=[begin,start+b,s],qualifiers=q,state=state(q),roles=coded(s,ROLE,begin),
                        objects=offsets(s,OBJECT,begin),scope=offsets(s,SCOPE,begin)))
    return out
def locators(v,prior_refs):
    # Explicit mentions and text anchors belong to the old state. Do not backdate new documents.
    return {d['id']:d['text'] for d in v['截至当前的原件'] if d['id'] in prior_refs and d['id'] not in v['本期新增'] and not old.analyze(d)['low']}
def index_docs(docs):
    explicit={k:re.compile(r'(?<![a-zA-Z0-9_.])'+re.escape(k)+r'(?![a-zA-Z0-9_.])') for k in docs}
    # Verbatim bounded lookup only. Keep a hit only when the anchor occurs once in the document.
    inv=defaultdict(list)
    for k,s in docs.items():
        for m in re.finditer(r'(?=([a-zA-Z0-9_.:-]{6}|[\u4e00-\u9fff]{6}))',s):
            inv[m[1]].append((k,m.start()))
    return explicit,inv
def anchors(text,start,docs,idx):
    explicit,inv=idx
    refs=[[k,start+m.start(),start+m.end(),m.group()] for k,p in explicit.items() for m in p.finditer(text)]
    cand={}
    for a in range(len(text)-5):
        key=text[a:a+6]
        if len(inv.get(key,[]))!=1:continue
        k,l=inv[key][0];s=docs[k];b=a+6
        while b<len(text) and l+b-a<len(s) and text[b]==s[l+b-a]:b+=1
        if k not in cand or len(cand[k][-1])<b-a:cand[k]=[k,start+a,start+b,l,l+b-a,text[a:b]]
    return dict(mentions=refs,align=[cand[k] for k in sorted(cand)])
def frames(v,seg,refs):
    body=v['上一份工作稿'];docs=locators(v,refs);idx=index_docs(docs);head=None;out=[];last=0;block=-1
    for s in seg:
        a,b=s['start'],s['end'];f=body[a:b];k=s['key']
        if f!=s['fragment'] or a<last:raise ValueError('broken position')
        heading=anyof(r'^\s*#{1,6}\s+',f)
        if heading or not out or '\n' in body[last:a] or anyof(r'^\s*[-*+]\s+',f):block+=1
        if heading:head=k
        part=atoms(f,a)
        assert ''.join(t['span'][2] for t in part)==f
        out.append(dict(key=k,span=[a,b,f],heading=heading,title=head,block=block,atoms=part,
                   roles=sorted(set(r for t in part for r in t['roles'])),qual=sorted(set(r for t in part for r in t['qualifiers'])),
                   explicit_scope=sorted(set(x[2] for t in part for x in t['scope'])),
                   refs=anchors(f,a,docs,idx),kind='原稿待核'))
        last=b
    return out
def directive(v):
    task=v['当前任务'];rule=v['共同委托']
    events={'失效或结束':r'已结束|截止|撤销|过期|取消|作废|不再','再次指定':r'再次|重启|重开|重新指定|再按|恢复(?:执行|启用|原定|上次|原有)|仍按|照上次',
            '转入常规':r'日常|恢复常规|常规批量','阶段语境':r'预演|内部|对外|新一轮|下一轮|本次|当次|本期|第[一二三四五六七八九十\d]+次'}
    local=anyof('内部工作|仅供内部|内部同事|无需外发',rule) and anyof('参数|取值|配置|编码|技术条件',task) and anyof('能否|可否|判断|是否',task)
    external=anyof('外发|对外|实际发送|发给|发往|审批|批准|授权|谁来发送|收件人|直接发布|发布通知|发送给|转发给|推送',task)
    local=local and not external
    return dict(task=spans(task,r'[^。！？\n]+[。！？]?'),cues=coded(task,events),internal_assessment=bool(local))
def structured(cs):
    # The semantic keys already specify their scope and status. Keep each original object intact.
    out=[]
    for c in cs:
        t=c['仅指此条件']
        out.append(dict(source=deepcopy(c),atoms=atoms(t,0),scope=c['适用范围'],historical_status=c['状态'],
                        quote_ids=[h['id'] for h in c['依据']],item=c['事项']))
    return out
