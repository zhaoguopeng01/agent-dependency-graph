"""G4-rc11. Conservative, single-document retrieval cues, never permissions.

Standalone and deterministic. Same input format as rc10. No model, archive,
reference graph, previous predictions or downstream event in the input.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

METHOD = 'structure11.1'
WINDOW = 6
HEADING = re.compile(r'^\s*(#{1,6})\s+')
BULLET = re.compile(r'^\s*(?:[-*+]\s+|\d{1,3}[.、)]\s*|[(（][一二三四五六七八九十\d]{1,3}[)）]\s*)')
CONTROL = re.compile(
    r'仅限|仅供|仅在|不得|禁止|暂缓|待审|待批|尚未批准|暂不|不对外|不发送|不可|'
    r'限于|暂停|适用范围|内部|外部|对外|公开稿|草稿|候发|前提|需核|待办|待核|'
    r'操作流程|操作要求|执行条件|本期|本轮|本次|第[零一二三四五六七八九十\d]+[期轮批]|'
    r'\b(?:internal only|draft|do not (?:send|publish)|preconditions|requirements)\b', re.I)
LIST_LABEL = re.compile(
    r'^(?:\*\*|__)?(?:(?:待办|待核|待处理|已完成)(?:事项|项目)?|目前状态|当前状态|结论|执行条件|适用范围|'
    r'后续安排|执行要求|注意事项|操作要求|限制条件|前提|范围|要求|步骤)'
    r'(?:\*\*|__)?\s*[：:。]|^(?:\*\*|__)[^。；]{1,24}(?:\*\*|__)\s*[：:]?$')
BARRIER = re.compile(
    r'(?:并非|不是|而非|无须|无需|无关|不相干|不适用|已撤回|已撤销|已作废|已失效|'
    r'不再|排除|不成立|不能由|不足以|不以|不构成|不支持|无法推出|'
    r'已经(?:撤销|撤回|废止|失效|作废)|'
    r'(?:没有|不能|禁止|未曾|不可|勿|不要|严禁|不应|无法)[^。；，,]{0,8}(?:依据|依照|依赖|基于|参见|引自|取自|遵循)|'
    r'(?:反例|例句|例子|下列说法|原话|假设|举例|仅作示范|仅供演示)|'
    r'[“「『][^”」』]{0,32}(?:基于|按照|根据|依据|依赖|遵循)|'
    r'(?:不|不得|不可|未|不能|没有|拒绝|并不|并未|不应|禁止|不宜|勿|不要|严禁)(?:以|依|采|引|用|按|基于|参考|取决于|需要|说明|证明|确认|支持|使用|来自|遵循|要求)|'
    r'\b(?:not|without|unrelated|superseded|except|instead of)\b)',re.I)
OLD = re.compile(r'上[一]?[轮期版批]|旧[轮期版批]|原[轮期版批]|以往|上次|此前|先前|\bprevious\b',re.I)
NEW = re.compile(r'本[次期轮版批]|新[轮期版批]|当[前期]|现行|本次|\bcurrent\b',re.I)
VERSION = re.compile(r'第[零一二三四五六七八九十\d]+[期轮批版]|(?<![\w.])[vV]\d+(?:\.\d+)*(?![\w.])',re.ASCII)
INTERNAL = re.compile(r'仅(?:限|供)?内部|不对外|内部(?:稿|材料|使用)|internal only',re.I)
PUBLIC = re.compile(r'(?<!不)对外(?:稿|版本|发布|使用|公开)|公开发布|公开稿|external only',re.I)
LABEL = re.compile(r'^(?:\*\*)?(?:[(（【\[])?([A-Za-z][\w.-]{0,23}|[\u3400-\u9fff]{2,12}|\d{1,4})(?:[)）】\]])?(?:\*\*)?\s*[：:]',re.ASCII)
NAME = r'(?:【[^【】]{1,32}】|\[[^\[\]]{1,32}\]|《[^《》]{1,32}》|`[^`]{1,32}`|[A-Za-z][A-Za-z0-9_@.-]{0,31}(?![A-Za-z0-9_@.-]))'
REF = re.compile(r'(?:依据(?:为|是)?|根据|基于|来源于|引自|取自|依赖于?|依照|遵循|以(?=【|《|\[)|详见|参见|'
                 r'\b(?:based on|requires|depends on|according to)\b)\s*('+NAME+r'(?:\s*(?:和|与|及|、|以及|且|或|\+|\band\b|\bor\b)\s*'+NAME+r')*)',re.I)
IDENT = re.compile(NAME)
INFER = re.compile(r'^(?:因此|故而|由此(?:可见|可知)?|所以|据此|因而|为此|这意味着|这说明|如此一来|'
                   r'consequently\b|therefore\b|as a result\b|this implies\b)',re.I)
EXPLAIN = re.compile(r'^(?:理由是|原因是|理由为|依据是|因为|这是由于|这是因为|其依据为|其原因在于|because\b)',re.I)
STEP = re.compile(r'^(?:如|若|如果)(?:仍|未|不|再)?(失败|成功|通过|获批|满足|达标|完成|报错|批准)(?:后|了|时)?[，,:：]',re.I)
ACTIONS = {
    '失败':r'尝试|试验|运行|执行|测试|检查|验证|检验|复核|试用|试跑|重试',
    '成功':r'尝试|试验|运行|执行|测试|检查|验证|检验|复核|试用|试跑|重试',
    '通过':r'复核|投票|测试|验证|校验|验收|审批|审查|检查|审核|检验',
    '获批':r'审批|批准|报批|申请|审签|授权',
    '批准':r'审批|批准|报批|申请|审签|授权',
    '满足':r'条件|要求|限额|标准|指标|门槛|限值',
    '达标':r'标准|指标|门槛|限值|阈值',
    '完成':r'开始|请先|先行|须先|首先|执行|运行|实施|办理',
    '报错':r'执行|运行|测试|试跑|重试|启动',
}
REFERENT = re.compile(
    r'(?:上述|前述|这一|该|此)(?:份|个|项|批|组|条|轮|次)?'
    r'(报告|文件|条件|例外|版本|证据|记录|限制|要求|规则|方案|结论|日志|结果|指标|数据|样本|批次|设置|参数|试验|测试|配置|问题|命令|项目|通知|建议|决议|决定|审批|轮次|文档|数值|门槛|标准|时限|期限|测量|步骤|小节|条款)')
PAIR = re.compile(r'^(?:其中|对|按|据|根据|基于|在)?(前者|后者|前两项|上述两项|以上两项|两者|二者|前两条)')
RESET = re.compile(r'^(?:另外|另案|其他事项|另一方面|转至|改为|切换到|另一个|而本期|另据|题外)')
# Same definition as rc10 for positions. Only candidate directions are exposed.
@dataclass
class Unit:
    key:str
    raw:str
    plain:str
    section:int
    bullet:bool
    title:bool
    inline:bool
    line:bool

def _read(parts):
    ids=set()
    section=-1
    out=[]
    for i,p in enumerate(parts):
        if not isinstance(p,(tuple,list)) or len(p) not in (2,3):raise ValueError('expected (key,text[,newline])')
        k,s=p[:2]; line=p[2] if len(p)==3 else True
        if not isinstance(k,str) or not k.strip() or k in ids or not isinstance(s,str) or not s.strip() or type(line)!=bool:
            raise ValueError('missing or duplicate frame')
        ids.add(k)
        t=s.strip()
        title=bool(HEADING.match(t));bullet=bool(BULLET.match(t))
        if title:section=i
        content=BULLET.sub('',HEADING.sub('',t)).strip()
        inline=bool(LIST_LABEL.match(content)) and (line or bullet)
        plain=content.strip('*_ \t')
        out.append(Unit(k,t,plain,section,bullet,title,inline,line))
    return out

def conflict(s,t):
    """Scope switches only remove cues. Lack of a switch is not a proof."""
    if (OLD.search(s) and NEW.search(t)) or (NEW.search(s) and OLD.search(t)):return True
    a,b=set(VERSION.findall(s)),set(VERSION.findall(t))
    if a and b and a!=b:return True
    return bool((INTERNAL.search(s) and PUBLIC.search(t)) or (PUBLIC.search(s) and INTERNAL.search(t)))

def suggest(parts):
    """Return unique directed retrieval proposals in document order."""
    units=_read(parts)
    labels=defaultdict(set)
    for i,f in enumerate(units):
        labels[f.key].add(i)
        if m:=LABEL.match(f.plain):labels[m[1]].add(i)
    proposals={}
    def add(a,b,kind,basis,*,scope=False):
        if a==b:return
        x,y=units[a],units[b]
        if x.section!=y.section or conflict(x.raw,y.raw):return
        if not scope and (BARRIER.search(x.raw) or BARRIER.search(y.raw)):return
        proposals.setdefault((a,b),dict(src=x.key,dst=y.key,kind=kind,basis=basis.strip()[:16]))
    base=0
    label=None
    for j,u in enumerate(units):
        if u.title:
            base=j+1;label=None
            continue
        if RESET.match(u.plain):base=j;label=None
        if u.section>=0:
            owner=units[u.section]
            if CONTROL.search(owner.raw) and not conflict(owner.raw,u.raw):
                add(u.section,j,'范围',owner.plain,scope=True)
        if u.line or u.bullet:label=None
        if label is not None:add(label,j,'范围',units[label].plain,scope=True)
        if u.inline:label=j
        if BARRIER.search(u.raw):continue
        text=LABEL.sub('',u.plain).strip()
        # Use literal identities only. In a joint clause, one ambiguous name
        # invalidates the entire group. No first-match or fuzzy-name fallback.
        for m in REF.finditer(text):
            subj=IDENT.findall(text[:m.start()])
            if any(s.strip('[]【】《》`') in labels and j not in labels[s.strip('[]【】《》`')] for s in subj):continue
            names=[s.rstrip('.').strip('[]【】《》`').strip() for s in IDENT.findall(m[1])]
            slots=[labels.get(s,()) for s in names]
            if not all(len(slot)==1 for slot in slots):continue
            ids=[next(iter(slot)) for slot in slots]
            if j in ids or len(ids)!=len(set(ids)) or any(units[i].section!=u.section or
                    BARRIER.search(units[i].raw) or conflict(units[i].raw,u.raw) for i in ids):continue
            if re.match(r'\s*(?:和|与|以及|及|或|且|、|\+|而非|但)',text[m.end():]):continue
            for i in ids:
                add(i,j,'操作前提' if re.search('执行|开始|启动|须|需要|必须|requires',text) else '支撑',m[0])
        if j<=base:continue
        previous=units[j-1]
        if m:=PAIR.match(text):
            if j>=base+2 and units[j-2].bullet and previous.bullet and not (j>=base+3 and units[j-3].bullet):
                inds={'前者':[j-2],'后者':[j-1]}.get(m[1],[j-2,j-1])
                if not any(BARRIER.search(units[i].raw) or conflict(units[i].raw,u.raw) for i in inds):
                    for i in inds:add(i,j,'指代',m[1])
            continue
        # New bullets start a separate subtopic. Do not import a previous
        # unrelated list item's assumptions via local discourse markers.
        if u.bullet or u.inline:continue
        start=max(base,j-WINDOW)
        for i in reversed(range(start,j)):
            if units[i].bullet or units[i].inline:
                start=i;break
        if m:=INFER.match(text):add(j-1,j,'支撑',m[0])
        if m:=EXPLAIN.match(text):add(j,j-1,'支撑',m[0])
        if m:=STEP.match(text):
            if re.search(ACTIONS[m[1]],previous.plain):
                add(j-1,j,'操作前提',m[0])
        if re.match(r'^(?:然后|再|随后|其次)',text) and re.search('须先|请先|先行|首先|第一步',previous.plain):
            add(j-1,j,'操作前提','先后步骤')
        if text.startswith('否则') and re.match('^(?:若|如|如果|只有|仅当|当|除非|必须|须先|请先)',previous.plain):
            add(j-1,j,'操作前提','条件的另一分支')
        for m in REFERENT.finditer(text):
            # Recency alone is not a discriminator. If a second plausible
            # antecedent appears, abstain rather than following the last one.
            choices=[i for i in range(start,j) if m[1] in units[i].plain]
            if len(choices)==1:
                c=choices[0]
                if not any(conflict(units[i].raw,u.raw) or conflict(units[i].raw,units[c].raw)
                           for i in range(c+1,j)):add(c,j,'指代',m[0])
    # A reciprocal pair has conflicting orientation. Defer both to review.
    return [edge for pair,edge in sorted(proposals.items())
            if pair[::-1] not in proposals]
