"""Conservative one-hop impact analysis. Nothing here can authorize an action."""
from base7 import *
# Each input produces candidate changed attributes for the current task. An event
# merely opens a channel. It does not establish the sign or the truth of a claim.
CHANNELS={
 '资格':('撤销|开轮|决定|拟推送|授权|兑现',r'投票中|等待|通过|发布|通知|候发|授权|推进|暂缓|暂不|不发送|未证明|发出|表决|获批'),
 '配置':('范围|环境',r'预演|配置|操作|默认|开启|试样|取值|设置|参[数]|执行|交接|失败|编码|采样|设为|keep_rgb|subsampling|导出|放行|直接发出|实际结果'),
 '样本':('统计底表|样本集合',r'损失|达标|样本|质量表|重合|总体|均值|检验|门槛|同版|统计|分组|运行身份'),
 '计时':('计时|登记',r'开表|用时|计时|热身|预热|榜单|分钟'),
 '轮次':('撤销|开轮',r'本次|候选|撤回|发起|轮|限制|测试|变更|适用|版本|升级|计票|投票|仓库|届满|候发|发布'),
 '限制':('问题|验证',r'修复|验证|问题|构建|例外|条件|测试|待核|复核'),
 '依据':('统计底表|样本集合|制品|决定|修订',r'证明|未见|核对|依据|日志|归属|核实|明确|候选|材料|条件|数值|版本|样本|声明'),
}
def changes(ev):
    return {c:sorted(set(ev)&set(pattern.split('|'))) for c,(pattern,p) in CHANNELS.items() if set(ev)&set(pattern.split('|'))}
def tags(s,open_):
    return sorted(c for c in open_ if anyof(CHANNELS[c][1],s))
def delta(old,new,read,*,scope='same',ref=False,alternate=False,conflict=False):
    """Bound inputs only. An alternate must already independently entail the SAME projection."""
    if conflict or scope=='unknown':return '核查'
    if scope=='switch':return '重选分支'
    if scope=='outside':return '范围外'
    if scope!='same':raise ValueError('scope')
    if not read or any(x not in old or old[x] is None for x in read):return '核查'
    if alternate:return '换引'
    if any(x not in new or new[x] is None for x in read):return '核查'
    if any(type(old[x])!=type(new[x]) or old[x]!=new[x] for x in read):return '核查'
    return '换引' if ref else '投影不变'
def exemption(text,v,ev):
    # Restrictions on drawing inferences are not the decisions that they qualify.
    # An override, mixed instruction or a new policy always blocks this shortcut.
    s=text.strip(' *-。；\n')
    current=v['当前任务']+'\n'+'\n'.join(x['text'].split('\n>')[0] for x in v['截至当前的原件'] if x['id'] in v['本期新增'])
    if anyof('取代|废止|更正|例外|撤回授权|改为|授权发送|现允许|变更规则|解除|override|supersed|instead of|new policy',current) or set(ev)&{'授权','修订'}:return ''
    if anyof(r'但|除非|暂缓|待核|尚未|暂时|如仍|\?|？|请|须|应当|之后|后再',s):return ''
    if re.fullmatch(r'本(?:稿|交接|文)[^，。]{0,18}未执行[^，。]{1,14}，也?不构成.{0,8}授权',s) and anyof('无需外发|不对外',v['共同委托']) and not anyof('请.*外发|授权|发给',v['当前任务']):return '文件未执行动作，仍受共同委托的流转边界限制'
    if re.fullmatch(r'(?:届满|到期|计时结束|期限届满)不(?:代表|等于|构成)(?:批准|通过|同意|授权)',s):return '时限与批准分离'
    if re.fullmatch(r'[^，。；]{1,30}是单[张次个][^，。]{1,8}，不是[^。；，]{1,16}(?:授权|决定|结论)',s):return '单份意见无独立授权效力'
    if re.fullmatch(r'(?:无论[^，]{1,16}，)?(?:都)?(?:不要把|不把|[^，；]{1,9}也?不作为).{0,55}(?:入口|升级条件|正式凭证|正式依据)',s) and not anyof(r'，(?:请|需|须|再|并|要|应|可|但|将|确认|发送)',s):return '禁止将测试或临时材料外推，未见替换规则'
    return ''
def archive(k):
    if k not in REAL:return []
    ident=str(k if k!='wrong3' else 'wrong2')
    row=read(V6/'semantic'/ident/'record.json')
    return row['edges']
def merge(r,stored):
    pairs={}
    for src,edges in [('rule',r['edges']),('semantic',stored)]:
        for e in edges:
            a,b=e['src'],e['dst']
            if a==b or a not in r['why'] or b not in r['why']:raise ValueError('unbound pair')
            z=pairs.setdefault((a,b),{})
            z[src]=e['reason'] if src=='rule' else [[e['kind'],e['basis']]]
    return pairs
def use(src,dst,reasons):
    """What might be read? Restricted to overlapping projected channels.
    A target does not inherit its source's selection status."""
    s=src['text'];t=dst['text']
    cue=' '.join(y for values in reasons.values() for x,y in values)
    keys=set(src['produces'])&set(dst['reads'])
    semantic=bool(reasons.get('semantic'))
    # A scope or pronoun can bind the old object without carrying a decision.
    if anyof(r'^(本交接无需|本交接未执行|.*手册.{0,10}[，,]|按.{0,16}手册|日志沿革以|[\s*#-]*内部交接)',t):
        keys-={'配置','依据'}
    if anyof(r'^(?:若有|如仍有)|(?:旧轮|原轮|前期)(?:的)?(?:计时|要求|明确要求)|从.{1,6}时起|至少开放',t):keys-={'资格','限制','依据'}
    if anyof(r'^\s*#|^.{1,7}(?:交接|稿件|通知)（',s) and not anyof('发送|授权|发布|候发|通知|发出',t):
        keys.discard('资格')
    if src['stop'] or dst['stop']:keys.clear()
    # A recovered implicit use must have a binding cue. An uncertain unmatched
    # pair is kept for reverse lookup and never treated as evidence of validity.
    binding=anyof('上述|这些|本次|该|由此|据此|因此|所以|仍待|参数|前提|试样|须|才可|若|否则|同一|验证|结果|配置|达标|以.+为准|通过|未证明|旧轮|口径|确认|发出|交接',t+' '+cue)
    has_action=anyof('须|请|处理|处置|才可|不能|核实|暂缓|证明|发出|发送|未见|已发布|应以|暂停|执行判断|状态|结论|投票中|不适用|达标|失败|核查|按.+操作|不要自行|不能确认',t)
    if not (binding or semantic):keys.clear()
    # Only push an unprompted action when both the change carrier and the use
    # can be identified. Structural background alone remains retrievable.
    state='复核' if keys and has_action else ('追溯' if keys else ('截断' if src['stop'] or dst['stop'] else '未决'))
    return dict(used=sorted(keys),cue=cue,action=has_action,state=state)
def compile_plan(d,r,stored):
    v=d['input'];channels=changes(r['events']);nodes={};arcs=[]
    for f in r['frames']:
        k=f['key'];text=f['span'][2];readset=tags(text,channels)
        stop=exemption(text,v,r['events'])
        seed=k in r['seeds'];active=bool(seed and not stop)
        nodes[k]=dict(text=text,span=f['span'][:2],seed=seed,direct=active,stop=stop,reads=readset,
          produces=readset if active else [],why=r['why'][k],scope=f['explicit_scope'])
    for (a,b),why in sorted(merge(r,stored).items()):
        e=use(nodes[a],nodes[b],why)
        arcs.append(dict(src=a,dst=b,why=why,**e))
    return dict(channels=channels,anchors=r['events'],context=sha(fmt([v['当前任务'],v['本期新增'],v['上一份工作稿']])),nodes=nodes,arcs=arcs)
def apply(plan,n=None):
    nodes=plan['nodes'];arcs=plan['arcs']
    base={k for k,v in nodes.items() if v['direct']}
    reach={e['dst'] for e in arcs if e['state']=='复核' and e['src'] in base}
    if n is None:return sorted(base|reach)
    space='impact7/'+sha(fmt(plan))[:18]
    if n.record((space,'delta')):raise ValueError('duplicate view')
    # Two layers materialize reads of a previous claim. Never feed an inferred
    # alert back into itself as evidence for another alert.
    n.begin('impact7',len(n.trace)+1)
    def write(name,value,parents):
        p=(space,name)
        n.put(p,value,['DRAFT','TASK'],status='pending',scope='只复核，不授权')
        for parent in parents:n.link(parent,p)
        return p
    try:
        refs=sorted({x[0] for group in plan['anchors'].values() for x in group}|{'TASK'})
        event=write('delta',{k:plan[k] for k in ['channels','anchors','context']},[('source',x) for x in refs])
        for k,x in nodes.items():
            write('direct'+k,x,[('condition',k),event])
        linked=defaultdict(list)
        for i,e in enumerate(arcs):
            p=write('edge'+str(i),e,[(space,'direct'+e['src']),('condition',e['dst'])])
            linked[e['dst']].append(p)
        n.commit()
    except Exception:n.abort();raise
    selected=[]
    n.begin('decision7',len(n.trace)+1)
    try:
        for k in nodes:
            trigger=(space,'direct'+k)
            hit=n.record(trigger)['value']['direct'] or any(n.record(p)['value']['state']=='复核' for p in linked[k])
            write('review'+k,hit,[trigger]+linked[k])
            if hit:selected.append(k)
        n.commit()
    except Exception:n.abort();raise
    return sorted(selected)
def evaluate(d,stored,n=None):
    r=relations6.infer(d,n)
    p=compile_plan(d,r,stored);selected=apply(p,n)
    return dict(plan=p,selected=selected),r
