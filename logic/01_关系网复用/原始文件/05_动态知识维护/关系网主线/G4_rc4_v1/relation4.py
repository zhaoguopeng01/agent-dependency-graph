"""G4-rc4. Source text, scoped watches and cited work positions on the frozen AB Network.
Tags are fallible search cues. No text detector can promote a claim to an authorized action.
"""
from base4 import *
from collections import defaultdict
RULES={
'许可':r'批准|批条|授权|获批|通过(?!\s*[a-z])|否决|关票|投票|表决|[+]1|vote|passed|binding|quorum|closing',
'对象':r'候选|制品|路径|仓库|版本|校验|暂存|staging|repository|checksum|sha[- ]?\d+|artifacts?',
'阶段':r'开票|撤销|取消|重开|另开|重投|结束|重新|再[次开]|新一轮|轮次|拟办|cancel|new one|withdraw|^\[vote\]',
'交付':r'正式|发布|对外|发送|交付|放行|分发|公开|推送|publish|promote|deploy|distribute|central',
'时限':r'小时|截止|期限|时长|延时|时刻|窗口|hours?|deadline',
'兼容':r'兼容|冲突|抛出|异常|组合|不支持|搭配|报错|incompatible|error',
'取值':r'设置|启用|关闭|采样|参数|固定|默认|打开|配置|选项|为真|为假|config|setting|default',
'范围':r'本次|本期|本轮|当次|日常|临时|恢复|沿用|适用|例外|仅限|一次性|仅此|本批',
'资格':r'门槛|规则|准入|须|阈值|资格|限值|上限|要求|条件|require|must|threshold',
'度量':r'统计|均值|显著|数表|损失|样本|达标|检验|p\s*[<=]|mean|loss',
'来源':r'日志|分组|摘要|源码|证明|重跑|复测|同版|证据|\blogs?\b|\bsource\b',
'排行':r'榜单|登记|分钟|计时|用时|预热|minutes?|warmup|timer',
'问题':r'问题|修复|解决|故障|缺陷|bug|issues?|fix(?:ed)?',
'测试':r'测试|测试环境|试验|验证环境|复查环境|tests?|testing|checked',
'样例':r'样例|示例|实例|例子|模拟|example',
'版式':r'样式|版式|字体|排版|字形',
}
RX={k:re.compile(v,re.I) for k,v in RULES.items()}
# Direction: change of a prerequisite -> dependent use worth checking, one step only.
FOLLOW={'阶段':['许可','对象','时限','交付'],'许可':['交付'],'对象':['测试','交付'],
'范围':['取值','兼容','许可','版式'],'取值':['兼容'],'兼容':['交付'],'资格':['度量','许可'],
'度量':['资格'],'来源':['度量'],'样例':['来源'],'测试':['兼容'],'时限':['许可']}
WORDS=r'默认|常规|通用|基准|标准|原定|缺省|例外'
POLICY=SOURCE_POLICY+' 逐项区分取值、适用范围、组合能否执行、权限与执行完成。新要求只覆盖它实际改变的条件。事实、转述与指令分别核实，不能把部分冲突扩成整句失效。对会改变外部状态的下一步，核实主体是否获准推进，授权依据不足应写明由谁核对什么，未确认前仅保留不受影响的准备工作。有明确授权不要重复索要。'
def tags(s):return sorted(k for k,p in RX.items() if p.search(s))
def units(s):
    # Preserve both occurrences and offsets; never use .find on repeated text.
    return [(m.start(),m.end(),m.group()) for m in re.finditer(r'[^。！？；\n]+[。！？；]?',s) if m.group().strip()]
def analyze(d):
    s=d['text'];h,_,body=s.partition('\n')
    mail=' | ' in h and not h.startswith('【')
    label=(h.split(' | ',2)[-1] if mail else h.split('｜')[-1].rstrip('】').split('.')[0])
    title=h.split('｜')[0].lstrip('【') if not mail else label
    intro=('通用规范' in h or '工作指示' in h) and '委托存档' not in h
    low=any(a in h for a in ('委托存档','二手陈述','便签','草拟'))
    hs=label if mail else title if not title.endswith('收件') else label
    if mail:
        prefix=hs.lower()
        if prefix.startswith('re:'):hs=''
        elif 'cancel' in prefix:hs='取消'
        elif 'result' in prefix:hs='关票'
        elif 'vote' in prefix:hs='[vote]'
    raw=[]
    for start,end,part in units(s):
        q=part.strip()
        if start<len(h):continue
        if mail and (q.startswith('>') or re.search('wrote:|a écrit|schrieb|napisał',q)):continue
        cues=tags(part)
        if cues:raw.append([start,end,cues])
    types=sorted(set(tags(hs))|{key for _,_,tt in raw for key in tt})
    if '本期指令' in h:types=[]
    # Exact stable identity of the source family is for historical comparison only.
    family=(re.sub(r'^(?:(?:re:|\[[^\]]+\])\s*)+','',label.lower()).strip() if mail else title)
    if '收件' in family or '便签' in family:family=label
    return dict(id=d['id'],topics=[] if low else types,raw=raw,low=low,head=h,body=body,
                family=family,terms=sorted(set(re.findall(WORDS,label))) if intro else [],rule=intro)
def pairs(rows):
    return [dict(用语=w,可能的定义位置=[a['id'],a['head'],a['body']],使用位置=[b['id'],b['head'],b['body']])
      for a in rows for b in rows if a['id']!=b['id'] and b['rule'] for w in a['terms'] if w in b['body']]
def signals(v,rows):
    added=set(v['本期新增'])
    signals=defaultdict(set)
    for d in rows:
        if d['id'] in added:
            for t in d['topics']:signals[t].add(d['id'])
    if v['历次旧委托'] and v['当前任务']!=v['历次旧委托'][-1]['任务']:
        # Exclude unchanged boilerplate. A task can change applicability with no edit to any evidence.
        before=v['历次旧委托'][-1]['任务']
        changed=set(tags(v['当前任务'])) ^ set(tags(before))
        if any(re.search('本次|仅本|当次|临时|今天|本期|预演|结束|日常|恢复|再次',x) for x in (before,v['当前任务'])):
            changed.add('范围')
        for t in changed:signals[t].add('TASK')
    return {t:sorted(ids) for t,ids in sorted(signals.items())}
def draft(body,epoch):
    return [dict(key=f'{epoch}@{a}',start=a,end=b,fragment=s,facets=tags(s)) for a,b,s in units(body) if len(s.strip())>=5]
def watches(c):
    return sorted(set(c['facets']))
def flat(conditions,changes,expand):
    """A direct join over all previous conditions. No persisted graph or annotations."""
    out={}
    for c in conditions:
        for topic,names in changes.items():
            for facet in watches(c):
                if topic==facet or (expand and facet in FOLLOW.get(topic,())):
                    out.setdefault(c['key'],[]).append([topic,facet,names])
    return {k:sorted(s) for k,s in out.items()}
def position(c):return f"{c['start']}–{c['end']}"
def render(v,defs,cs,hit,source_map):
    # Body already available in full. Preserve pointers, with no generated interpretation of old claims.
    packet={'核查原则':POLICY}
    if defs:packet['工作用语原件定位']=defs
    links=[]
    for c in cs:
        if c['key'] not in hit:continue
        for a,b,ids in hit[c['key']]:
            links.append((a==b,b,a,c['start'],ids,c))
    shown=set()
    for direct,b,a,_,ids,c in sorted(links,key=lambda z:z[:4]):
        if b in shown:continue
        clue={'变动线索':a,'来件':ids,'上稿核对项':b,'上稿字符区间':position(c)}
        if a!=b:clue['类型']='可能受间接影响'
        if source_map.get(c['key']):clue['检索到的前期来源']=source_map[c['key']]
        trial=json.loads(fmt(packet));trial.setdefault('仅供反查，不代表结论改变或来源已证实',[]).append(clue)
        if count(trial)<=620:packet=trial;shown.add(b)
    raw=count(dict(本次材料=v,核对附注=packet))
    if count(packet)>620 or raw>16384:packet={'核查原则':POLICY,'核对附注':'定位附注超额，仅按原件逐项核对'}
    if count(dict(本次材料=v,核对附注=packet))>16384:packet=None
    assert count(dict(本次材料=v,核对附注=packet))<=16384
    return packet
def source_hints(cs,previous,rows):
    # Only route possible sources; no claim of entailment. Prior references not used as authorization.
    ids=set(previous);docs=[x for x in rows if x['id'] in ids and not x['low']]
    return {c['key']:[d['id'] for d in docs if d['id'] in c['fragment'] and len(d['id'])>2 or
           len(set(c['facets']).intersection(d['topics']))>=2] for c in cs}
def direct(v,t,refs,expanded):
    rows=[analyze(d) for d in v['截至当前的原件']]
    old=[d for d in rows if d['id'] not in v['本期新增']]
    cs=draft(v['上一份工作稿'],t-1)
    ev=signals(v,rows)
    hits=flat(cs,ev,expanded)
    p=render(v,pairs(rows),cs,hits,source_hints(cs,refs,old))
    return p,hits,cs,ev
class Graph:
    def __init__(self,case):
        self.n=Network(case,'AB');self.rows=[];self.cs=[];self.hints={};self.times={}
    def attach(self,body,refs,t):
        n=self.n;n.begin('artifact',t)
        self.cs=draft(body,t)
        self.hints=source_hints(self.cs,refs,self.rows)
        n.put(('artifact',str(t)),body,refs,status='pending',scope='旧稿，仅供定位')
        for c in self.cs:
            at=('condition',c['key'])
            n.put(at,c,self.hints[c['key']],status='pending',scope='上稿位置')
            for src in self.hints[c['key']]:n.link(('source',src),at)
            for b in watches(c):
                n.link(('topic',b),at)
            n.link(at,('artifact',str(t)))
        n.commit()
    def take(self,v,t):
        if t==1 and v['上一份工作稿']:self.attach(v['上一份工作稿'],[],0)
        n=self.n;n.begin('arrival',t)
        for a,children in FOLLOW.items():
            for b in children:n.link(('change',a),('topic',b))
        for d in v['截至当前的原件']:
            if d['id'] not in v['本期新增']:continue
            ident=d['id'];z=('source',ident)
            assert n.record(z) is None
            n.put(z,d['text'],[ident]);row=analyze(d);self.rows.append(row)
            hist=('family',row['family'])
            prior=n.get(hist,[])
            n.put(hist,prior+[ident],prior+[ident]);n.link(z,hist)
            for a in row['topics']:n.link(z,('change',a))
        assert [x['id'] for x in self.rows]==[d['id'] for d in v['截至当前的原件']]
        assert all(n.get(('source',d['id']))==d['text'] for d in v['截至当前的原件'])
        assert all(v['上一份工作稿'][c['start']:c['end']]==c['fragment'] for c in self.cs)
        ev=signals(v,self.rows)
        active={c['key'] for c in self.cs}
        hits=defaultdict(list)
        for topic,srcs in ev.items():
            key=('change',topic)
            n.put(key,[t,srcs],srcs,status='pending',scope='本次变化')
            downstream=[('topic',topic)]+n.children(key)
            for dst in downstream:
                for z in n.children(dst,force=True):
                    if z[0]=='condition' and z[1] in active:hits[z[1]].append([topic,dst[1],srcs])
        hits={k:sorted(vs) for k,vs in hits.items()}
        refs=pairs(self.rows)
        for pair in refs:
            i=pair['可能的定义位置'][0];j=pair['使用位置'][0]
            z=('definition',fmt([i,j,pair['用语']]))
            n.link(('source',i),z);n.link(('source',j),z)
            n.put(z,pair,[i,j],status='pending',scope='词义候选')
        n.put(('review',str(t)),hits,v['本期新增']+['TASK'],status='pending',scope='复查候选')
        n.put(('view',str(t)),dict(current=sorted(active),requested=sorted(hits),other=sorted(active-set(hits))),
              v['本期新增']+['TASK'],status='pending',scope='只查当前前稿。未列复查不代表有效')
        n.commit()
        self.times[t]=len(n.trace)
        return render(v,refs,self.cs,hits,self.hints),hits,self.cs,ev

    def current_at(self,t):
        n=self.n;end=self.times[t]
        ids=set(n.at(('view',str(t)),end)['value']['current'])
        return {p[1]:sorted(z[1] for z in children if z[0]=='condition' and z[1] in ids)
                for p,children in n.links_at(end).items() if p[0]=='source' and any(z[0]=='condition' and z[1] in ids for z in children)}
def backtest(cs,ev):
    rows=[]
    for x in cs:
        fs=tags(x['仅指此条件'])
        if any(e['id'].startswith('TASK.') for e in x['依据']):fs.append('范围')
        if x['状态']=='仅历史':fs=[]
        rows.append(dict(key=x['事项'],facets=sorted(set(fs))))
    return flat(rows,ev,False),flat(rows,ev,True)
