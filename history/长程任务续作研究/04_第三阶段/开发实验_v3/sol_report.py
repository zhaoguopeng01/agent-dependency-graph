"""Generate the decision memo and the browser view from checked materials, never from live runs."""
from pathlib import Path
import json,sys,html,statistics,math
from sol_stats import D,ROOT,EARLY,read,summarise
NAMES={x['code']:x for x in read(ROOT/'selection.json')}
def pct(x):
    if abs(x)<.0005:return '0.0%'
    return f'{x:+.1%}'.replace('-','−')
def cnt(d):return f"{d['yes']}/{d['n']}"
def rat(k,x='cost'):
    r=k[x+'_ratio_change'];return pct(r['total']),pct(r['wall'])
def nfmt(x):
    return f'{x:,.1f}' if isinstance(x,float) else f'{x:,}'
def xcost(a,x='cost'):
    o=a[x];return f"{o['total']:,}",f"{o['wall']:,.1f}"
def head(s):
    g=s['all'];a,b=g['B']['screen'],g['M']['screen']
    w=g['pair']['points']
    result=f"普通复核与按交付复核的关键字段通过数分别为 {cnt(a)}、{cnt(b)}。"
    if w['unknown']:return result+f"仍有 {len(w['unknown'])} 对未决。"
    if not w['win'] and not w['loss']:return result+"没有新增通过，也没有新增失败。"
    return result+f"按交付复核新通过 {len(w['win'])} 次，新失败 {len(w['loss'])} 次。"
def net_description(pair):
    lo,hi=pair['net_bounds']
    return f"每项三轮，净变化 {lo:+d} 次" if lo==hi and lo else ("每项三轮，通过次数持平" if lo==hi else f"每项三轮，净变化在 {lo:+d} 到 {hi:+d} 次之间")
def net_detail(values):
    improved=sum(lo>0 for lo,hi in values.values());lost=sum(hi<0 for lo,hi in values.values());equal=sum(lo==hi==0 for lo,hi in values.values())
    if equal==len(values):return f"{equal} 个项目均持平"
    return f"{improved} 个项目净受益、{lost} 个项目净受损、{equal} 个持平，另有 {len(values)-equal-improved-lost} 个未定"
def paired_report(pair):
    d=pair['descriptive']
    if d is None:return "仍有争议，先报告净差上下界。"
    if all(lo==hi==0 for lo,hi in pair['net'].values()):
        return "每个项目的净差均为零，经验重抽样分布退化，不能据此证明真实总体等效或用零宽区间声称确定无效。项目逐一剔除后，同一字段净差仍为零。"
    return f"项目层配对均值差为 {pct(d['mean'])}，按项目重抽的描述性区间为 {pct(d['interval'][0])} 至 {pct(d['interval'][1])}，逐个去掉一个项目后为 {pct(d['leave_one_out'][0])} 至 {pct(d['leave_one_out'][1])}。"
def memo(s,data):
    from sol_observed import compute
    audit=compute(data)['summary']
    ob,om=[audit[x]['total'] for x in 'BM']
    g=s['all'];p=g['pair'];d=p['descriptive']
    b,m=g['B']['screen'],g['M']['screen']
    y,z=g['B']['cost'],g['M']['cost'];z0=g['I0']['cost']
    actual=s['actual_all'];primary=s['actual_core']
    tk=s['sensitivity']['total'];th=s['sensitivity']['wall']
    src=s['projects'];ti,tm=rat(g)
    a1,a2=rat(s['software']);c1,c2=rat(s['meetings'])
    cover=b['changed_evidence'];covm=m['changed_evidence']
    assert cover['n']==covm['n']

    exceptions=[r['code']+' '+r['key']+'（'+r['audit']+'）' for r in data if r['fields'] is not True]
    notes='、'.join(exceptions) if exceptions else '本次没有判为失败或未定的关键字段核查。'
    if exceptions:notes='失败或待定的核查包括 '+'、'.join(exceptions)+'。' 
    table=[]
    for key,label in (('all','合计'),('software','软件'),('meetings','会务'),('after_first','去掉首批')):
        u=s[key];x,u1=xcost(u['B']);v,u2=xcost(u['M']);t1,t2=rat(u)
        table.append(f"| {label} | {cnt(u['B']['screen'])} | {cnt(u['M']['screen'])} | {x} | {v} | {t1} | {u1} | {u2} | {t2} |")
    xx,tt=xcost(g['B'],'renewal');vv,uu=xcost(g['M'],'renewal')
    k1,k2=rat(g,'renewal')
    table.append(f"| 只计续作 | {cnt(b)} | {cnt(m)} | {xx} | {vv} | {k1} | {tt} | {uu} | {k2} |")
    tt='\n'.join(table)
    rr=[]
    for c,q in src.items():
        nt,ns=rat(q);a,aw=xcost(q['B']);v,vw=xcost(q['M'])
        changes='、'.join(str(x) for x in NAMES[c]['changed_units'])
        rr.append(f"| [{c}](cases/{c}.json) {NAMES[c]['name']} | {changes} | {cnt(q['B']['screen'])} | {cnt(q['M']['screen'])} | {a} | {v} | {nt} | {aw} | {vw} | {ns} |")
    projects='\n'.join(rr)
    group='、'.join(f"[第 {j} 批](sol-first/{j}/checked.json)" for j in range(1,s['last']+1))
    support=[]
    for key,lab in [('B','普通复核'),('M','按交付复核')]:
        u=s['first'][key]
        support.append(f"| {lab} | {cnt(u['screen'])} | {u['renewal']['total']:,} | {u['renewal']['wall']:.1f} |")
    for key,lab in [('F','自由续作'),('R','全读新增'),('Bp','普通复核同起点'),('Mp','按交付复核同起点'),('C','指定材料普通复核'),('D','指定材料按交付复核'),('X','同起点独立重做')]:
        u=s['extra'][key]
        support.append(f"| {lab} | {cnt(u['screen'])} | {u['cost']['total']:,} | {u['cost']['wall']:.1f} |")
    support='\n'.join(support)
    detail=''
    concentration=''
    if s['last']==6:
        detail='两组都少一项完整排除记录，出现在 Rollup 首轮的旧机器。共 64 个更高正式版本，本期新增的 29 个都出现在请求中，建档前已有的 35 个未逐条重现。两组都正确选为 3.29.5。旧选择仍然有效时，未重读旧候选并不意味着漏掉了需要修改的依据。'
        concentration='新增版本登记最多的 Rollup 单独算，M 的词元变化为 '+rat(s['projects']['S06'])[0]+'，请求耗时变化为 '+rat(s['projects']['S06'])[1]+'。剔除它后，总词元变化为 '+pct(tk['loo_by_source']['S06'])+'。'
    return f"""# 第三阶段决策备忘录 · Sol 关键实验

2026 年 12 月 18 日　｜　开发验证　｜　[交互查看](关键实验.html)　[项目对照数据](sol-first/analysis/projects.csv)　[执行进度](运行进度.html)

## 研究决策

**建议暂不扩大当前题型的准确率实验。** {head(s)}计入建档后，按交付复核的总词元变化为 {ti}，累计请求耗时变化为 {tm}。软件和会务表现不同，尚不足以据此主张普遍加速。

**更影响选题的是任务本身。** 一个无需模型的规则程序，用给定的初始配置或排班起步，此后只用上次结构化状态、固定业务规则和本期材料，就能连续还原 36/36 个时点、216/216 项行动。真实发生变化的有 73 项。当前样本能检验交付同步，对“必须回查更早依据”的能力缺少区分度。建议保留这批作自然对照，先核实新任务中有没有必须追回旧依据的决策。

## 1　比较的两种方法

- 6 个软件项目需要同时维护三个环境的版本配置和交班说明。6 个会议项目需要同步九份采访派单与群通知。使用有时间顺序的公开原件，团队、委托和旧工作稿为模拟。没有实际部署、安装或发送通知。
- 每个项目共用一次建档，沿各自文件和笔记连续续作三轮。普通复核 B 要求检查现行要求、文件一致性与误改。按交付复核 M 另要求理清原先谁在什么条件下做什么、依据和关联文件，再核对新增变化并同步。差别是工作指令。没有给 M 答案、优先文件或专有检索工具，也未实现自动证据图。
- GPT-6.2 Sol，medium。各组可查截至当时的全档，不限文件数。每次交接上限 42 万词元和 1,800 秒，大文件分页，通用防循环规则相同。被试按预定次序运行，首批后按用户要求优先完成关键比较，Sol 先行核查。已看到早期数据，本轮仅作开发判断。
- 每一组有 {b['n']} 个配对时点，来自 {len(src)} 个项目。一个项目的多轮相关。两组共用的建档不计入续作通过率。交付先查预算内提交、可导入表格或精确配置、群通知或交班中的关键行动，匿名核查可疑表达。尚未完成原方案的双模型独立评读、联合验收和独立人评。**表中数字是关键字段初核，整套交付成功率尚未测定。**

**关键的输入条件。** 逐份核对实际发送的请求后发现，B 的 {ob['previous_work_in_first_request']}/{ob['n']} 次、M 的 {om['previous_work_in_first_request']}/{om['n']} 次续作，第一条输入已经包含上次完整的对外交付文件。第二、三轮中，M 有 {om['previous_note_visible']} 次能看到上一轮的整份自用笔记，B 有 {ob['previous_note_visible']} 次。因而这组任务主要考察拿到旧稿后如何更新，不能代表从海量文件中重新找到旧稿的难度。[核对记录](sol-first/analysis/prior-observations.json)

## 2　准确性、变更与证据

- 双方同时通过 {len(p['points']['both'])} 次，同时失败 {len(p['points']['neither'])} 次。M 新通过 {len(p['points']['win'])} 次，新失败 {len(p['points']['loss'])} 次。另有 {len(p['points']['unknown'])} 对未决。{net_detail(p['net'])}。当前初核最多还能增加 {p['headroom']} 次通过。原定主模型的实用门槛是 36 次净多 4 次，不能把这个强模型结果当成本地主模型验收。
- 需要改动的时点 B 和 M 分别通过 {cnt(b['changed'])}、{cnt(m['changed'])}，无需改动的分别为 {cnt(b['unchanged'])}、{cnt(m['unchanged'])}。每组有 {b['actions']} 项结构化行动。在上轮正确且本轮应保持的动作中，B 和 M 新增结构化误改分别为 {b['stable_damaged']}/{b['stable_opportunities']}、{m['stable_damaged']}/{m['stable_opportunities']}。此处未排除所有自然语言误导。
- 以实际发送的输入为准，{cover['n']} 个变更动作中，普通复核有 {cover['raw']} 个能定位到目标原文行或整版日程，另有 {cover['bounded_search']} 个可从边界完整的检索结果确认编号消失。按交付复核对应为 {covm['raw']} 和 {covm['bounded_search']}。合并为 {cover['expanded']}/{cover['n']} 和 {covm['expanded']}/{covm['n']}。加查更高版本排除记录或上次刊登行后分别为 {cover['stronger']} 和 {covm['stronger']}。{detail}输入出现过原文无法证明模型使用了它，未定位到原文也不宜直接判为漏检。
- 看全部 {b['actions']} 项动作，合并原文与完整检索结果后，B 有 {ob['missed_row']} 项未定位到该类原文证据，M 有 {om['missed_row']} 项。其中真正需要变更的分别为 {ob['changed_among_missed']} 项与 {om['changed_among_missed']} 项。保留旧值可能有充分依据，不能以少读一行直接认定错误。
- {paired_report(p)}没有做确认性显著性声明。{notes}

## 3　两种复核方式的开销怎样变化

主表按每种方法单独部署计算，含一次共用建档。变化量为 M 除以 B 后减一。耗时按请求累计秒数计算，受服务负载等因素影响，不能当成模型价格或稳定的用户等待时间。

| 范围 | B 初核 | M 初核 | B 词元 | M 词元 | 词元变化 | B 秒 | M 秒 | 耗时变化 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
{tt}

- 各项目中有 {tk['lower']}/{len(src)} 个减少词元，变化中位数 {pct(tk['median'])}。逐个去掉一个项目，总词元变化范围为 {pct(tk['loo_range'][0])} 到 {pct(tk['loo_range'][1])}。实际请求耗时下降的项目为 {th['lower']}/{len(src)}，项目中位数为 {pct(th['median'])}，逐项剔除后的总体变化范围为 {pct(th['loo_range'][0])} 到 {pct(th['loo_range'][1])}。
- B 到 M，输入词元从 {y['input']:,} 到 {z['input']:,}，输出从 {y['output']:,} 到 {z['output']:,}。模型请求 {y['calls']} 到 {z['calls']} 次，工具操作 {y['ops']} 到 {z['ops']} 次，工作笔记写入 {y['notes_writes']} 到 {z['notes_writes']} 次。输入与生成的开销不同，不能按词元减少幅度直接推算速度。这些记录只能说明伴随变化。
- 软件项目词元与耗时分别变化 {a1} 和 {a2}，会务为 {c1} 和 {c2}。{concentration}首批已观察到费用趋势，故另报去掉首批的结果。单一项目只跑一次，未验证跨重复随机运行的稳定性。

## 4　为何要先核实任务是否依赖更早的档案

旧工作文件已经保留了大量有效信息。软件的运行环境、筛选规则固定，镜像只追加。若旧配置正确，新目标可由旧版与本期新增的可用最高版本比较得到。会议每次发布全量表，原排班已有选题号和记者，新表直接给出时地。消失的条目暂停，并保留上次有效时地。若在本期中间改过又撤下，只读末表有可能损失查账信息。本批没有因此改错。

| 只用上轮状态和当期材料 | 续作核对 | 动作字段正确 | 其中需变更 | 沿用上次版本或时地 |
|---|---:|---:|---:|---:|
| 软件 · 235 份当期新增镜像登记 | 18/18 | 54/54 | 45 | 9 |
| 会务 · 18 张各期最后整表 | 18/18 | 162/162 | 28 | 15 |
| 合计 | 36/36 | 216/216 | 73 | 24 |

该项在看到前三批初核后加做。程序从初始结构化文件起步，三次更新只继承自己上一轮的结果，先输出预测再核对。逐次重启进程、只传入上次状态与本期收件也复现了全部结果。会务换用本期全部 64 版新表同样正确。它用了领域专用规则，未生成说明或消息，不能和模型完整交付率直接比较。见[任务结构诊断](sol-first/任务结构诊断.md)。

## 5　下一步先做哪一件事

建议优先研究 **何时可以放心沿用旧成果，何时必须回查形成它的旧依据？** 先从未用过的新来源找自然变更，在看模型答案前，检查上次交付、现行规则和新收件是否足以唯一确定下一步。对声称需要回查的情形，保留一条能改变实际动作的旧原件，并核实旧交付或新消息中没有等价信息。减少无效检索和避免遗漏必须同时评价。

例如一个原本不适用的旧软件版本，在运行环境变更后可能重新成为可用的最高版本。如果它没出现在上次配置和新收件中，核对历史才有机会改变本轮结论。这是待检验的候选情形。自然样本中没有足够此类案例时，先放弃该数据源。不得按模型输赢选题或人为删去可用线索。

后续要比较普通复核、便宜的版本差分或规则检查、全部重读和选择性回查。保留上次状态已足够的项目来测无谓回查和误改。关键指标继续用按时完整交付、净新增正确、严重误改、总词元与请求耗时。只在基线确实发生可由补证纠正的交付错误时，再投入方法开发。

Qwen 27B 已暂停，13 次交接已封存，其中 7 次提交、6 次明确未能交付。另有一次进行到第 13 条请求。仅保留既有观察。例见[第 8 版整表所在的末次输入](runs/Q/T01/B1/step012/request.json)和[实际交付](runs/Q/T01/B1/final.json)。75507 的改时换厅已处理，但 74963、74556、75544、74544 都不再出现，排班和群通知仍派人出发。这个案例说明即使整表已经可见，仍可能漏掉“原来有、现在没有”的行动变化。仅一场会议，无法判断发生率或哪种方法有效。未下载 Qwen4，暂不把换模型作为解决任务区分度的办法。

## 附录 A　逐项目明细

每个项目连续三轮。变更项按先后顺序列出。每个项目单独计算两种方法的全路径成本，含建档。

| 来源 | 变更项 | B | M | B 词元 | M 词元 | 词元变化 | B 秒 | M 秒 | 耗时变化 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
{projects}

## 附录 B　首批的其他对照与账目

首批有两个项目。前四行各自在每个项目连做三轮，B 和 M 已包含在主表中，不重复计数。后五行均从自由续作首轮结束时的同一个状态出发，只做第二次交接。下表不加共用建档。普通复核和按交付复核在同起点各自查找原件时均通过 2/2，直接补充评测者选定的材料后也均通过 2/2。由于两组原本就通过了这两项，本批没有观察到补充依据挽救交付的案例。

| 首批条件 | 关键字段初核 | 词元 | 累计请求秒 |
|---|---:|---:|---:|
{support}

Sol 实际完成 {primary['n']} 次关键交接，其中 {g['I0']['screen']['n']} 次建档，两个方法各 {b['n']} 次续作。加首批附加 22 次为 {actual['n']} 次，模型调用共 {actual['calls']} 次，总词元 {actual['total']:,}，累计请求 {actual['wall']:,.1f} 秒。关键交接单独耗用 {primary['total']:,} 词元、{primary['wall']:,.1f} 秒。实际合计只计一次共用建档，共 {z0['total']:,} 词元、{z0['wall']:,.1f} 秒。格式异常 {actual['invalid']}，传输重试 {actual['retries']}，触发通用收尾 {actual['closing']} 次。B 和 M 在续作中显式请求草稿复核分别为 {ob['active_review']} 次和 {om['active_review']} 次。协议允许直接提交，无法据此判断模型内部是否进行了复核。推理和缓存属于输出和输入的子项，未重复相加。

本页仅统计统一接口第三版 Sol 被试运行。原设计的 432 次交接尚未全部执行，[第一版技术中止](../开发实验_v1/首批技术中止.md)和[第二版停滞](../开发实验_v2/首轮运行核查.md)的记录单独保留。资格测试、离线回放与评审也未混入本表。结果不代表 27B 主试验完成。无独立人评，不以本批作为确认性证据。

{group}。

[样本与来源](项目与交接清单.md) · [取样](取样约定.md) · [验收](task_rules.md) · [先行核查](Sol先行核查.md) · [优先顺序](主对照优先约定.md) · [暂停记录](paused-local/subjects-paused.json) · [汇总](sol-first/analysis/screen-summary.json) · [逐次交接](sol-first/analysis/handoffs.json) · [统计脚本](sol_stats.py) · [离线复核](sol-first/复核说明.md)
"""

def badge(x):
    col='down' if x<0 else 'up' if x>0 else 'neutral'
    return f'<span class="badge {col}">{pct(x)}</span>'
def dual(f):
    return ''.join('<div data-mode="'+mode+'"'+(' hidden' if mode=='renewal' else '')+'>'+f(mode)+'</div>' for mode in ['cost','renewal'])
def bars(s,mode):
    groups=[('all','总体'),('software','软件'),('meetings','会务')]
    a=['<div class="flexplot">']
    for item,title in [('total','总词元'),('wall','累计请求耗时 · 秒')]:
        a.append('<div><div class="barhead">'+title+'</div>')
        maxval=max(s[key][m][mode][item] for key,name in groups for m in 'BM')
        for key,name in groups:
            g=s[key];r=g[mode+'_ratio_change'][item];left=g['B'][mode][item];right=g['M'][mode][item]
            arialabel=f'{name}，普通复核 {nfmt(left)}，按交付复核 {nfmt(right)}，变化 {pct(r)}'
            a.append(f'<div class="barplot" aria-label="{arialabel}"><label>{name}</label><i style="width:{100*left/maxval:.3f}%"></i><b>{nfmt(left)}</b><i class="pair" style="width:{100*right/maxval:.3f}%"></i><b>{nfmt(right)}</b>{badge(r)}</div>')
        a.append('</div>')
    a.append('</div>')
    return ''.join(a)
def source_table(s):
    rows=[]
    for code,g in s['projects'].items():
        meta=NAMES[code];n=int(code[1:]);moves=' / '.join(str(i) for i in meta['changed_units'])
        b,m=g['B'],g['M'];outcome=cnt(b['screen'])+' · '+cnt(m['screen'])
        def values(mode):return f"{b[mode]['total']:,} → {m[mode]['total']:,}"
        def more(mode):
            return f"词元 {values(mode)}　·　请求耗时 {b[mode]['wall']:,.1f} → {m[mode]['wall']:,.1f} 秒　·　模型请求 {b[mode]['calls']} → {m[mode]['calls']} 次"
        def percent(k):return dual(lambda mode:badge(g[mode+'_ratio_change'][k]))
        def doc(key,label):return f'<a href="runs/G/{code}/{key}/final.json">{label}</a>'
        def arm(meth,label):
            texts=''.join(doc(meth+str(i),f'第 {i} 轮') for i in (1,2,3))
            return f'<div class="inline"><span>{label}</span>{texts}</div>'
        rows.append(f"""<tr class="mainrow" data-domain="{code[0]}">
<td class="who"><span class="code">{code}</span>{html.escape(meta['name'])}</td>
<td data-label="三轮变更项">{moves}</td><td data-label="B / M 通过">{outcome}</td><td>{dual(values)}</td>
<td data-label="词元变化">{percent('total')}</td><td data-label="耗时变化">{percent('wall')}</td>
<td><button class="more" aria-expanded="false" aria-controls="details-{code}" aria-label="展开或收起 {code} 交接记录">展开</button></td>
</tr>
<tr class="rowdetail" id="details-{code}" hidden><td colspan="7">
{dual(more)}
<div class="inline"><span>工作底稿</span>{doc('I0','建档')}<a href="cases/{code}.json">任务材料</a><a href="sol-first/{n}/checked.json">第 {n} 批核验</a><a href="assessment/{code}.json">核对依据</a></div>
{arm('B','普通复核 B')}{arm('M','按交付复核 M')}
</td></tr>""")
    return '\n'.join(rows)
def render(s,data,final=False):
    g=s['all'];x,y=[g[a]['screen'] for a in 'BM']
    c1,c2=[u['changed_evidence'] for u in [x,y]]
    a,b=rat(g)
    tag=lambda k:'aqua' if g['cost_ratio_change'][k]<0 else 'tan'
    def cost_description(mode):
        old,new=[g[v][mode] for v in 'BM']
        label='计入建档' if mode=='cost' else '只计续作'
        def delta(key):
            x=s[key][mode+'_ratio_change']['total']
            return ('减少' if x<0 else '增加')+f'{abs(x):.1%}'
        return f"{label}时，按交付复核在软件项目上使词元用量{delta('software')}，在会务项目上{delta('meetings')}。两类合计输入从 {old['input']:,} 变为 {new['input']:,} 词元，输出从 {old['output']:,} 变为 {new['output']:,} 词元。"
    note=dual(cost_description)
    proof=f"对 {c1['n']} 个有变更的动作，普通复核能在实发输入中定位到 {c1['raw']} 个目标原文行或完整日程，另有 {c1['bounded_search']} 个可从完整、有边界的检索返回核实编号已不再列出。按交付复核的对应数字为 {c2['raw']} 和 {c2['bounded_search']}。补查软件中更高版本的排除记录及暂停前最后刊登的原行后，两组分别可定位 {c1['stronger']} 和 {c2['stronger']} 项。"
    if s['last']==6:proof+='在 Rollup 旧环境的首次续作中，两组都见到本期 29 条更高版本的排除记录。此前的 35 条未在本期输入中逐条重现。两组仍然选对。'
    tpl=(ROOT/'sol_digest.template.html').read_text()
    from sol_observed import compute
    audit=compute(data)['summary']
    n=sum(audit[a]['total']['n'] for a in 'BM')
    kept=sum(audit[a]['total']['previous_work_in_first_request'] for a in 'BM')
    pref=f"两组共 {n} 次续作，其中 {kept} 次在第一条请求里已经得到完整的上一轮对外交付。当前设计主要考察手中有旧稿时如何同步更新。它无法单独检验智能体如何从大量历史文件中找到旧稿。"
    pairs={'PAIR':net_description(g['pair']),'PREFILL':pref,'PASS':cnt(x)+' · '+cnt(y),'TC':tag('total'),'WC':tag('wall'),'TOKEN':a,'TIME':b,
       'TN':str(s['sensitivity']['total']['lower'])+'/'+str(len(s['projects'])),'WN':str(s['sensitivity']['wall']['lower'])+'/'+str(len(s['projects'])),
       'PLOT':dual(lambda mode:bars(s,mode)),'PROJECTS':source_table(s),'COSTNOTE':note,
       'EVIDENCE':proof,'N':str(len(s['projects'])),'CORE':str(s['actual_core']['n'])}
    for k,t in pairs.items():
        assert tpl.count('@@'+k+'@@')==1
        tpl=tpl.replace('@@'+k+'@@',t)
    assert '@@' not in tpl
    if not final:tpl=tpl.replace('SOL　·　12 个来源　·　6 批初核',f"排版预览 · 仅 {s['last']} 批数据")
    return tpl
if __name__=='__main__':
    final=sys.argv[1]=='final'
    if final:
        s=read(D/'screen-summary.json');data=read(D/'handoffs.json')
        assert s['last']==6 and len(data)==106
        assert s['all']['B']['screen']['changed_evidence']['n']==73
        assert all(t['fields'] in (True,False,None) for t in data)
        assert read(EARLY/'state-only-comparison.json')['s']['all_last']['wrong']==0
    else:s,data=summarise(int(sys.argv[1]))
    out=memo(s,data)
    page=render(s,data,final=final)
    tmp=ROOT/'.sol-preview.html'
    tmp.write_text(page)
    if final:
        (ROOT/'Sol关键实验与方向判断.md').write_text(out)
        tmp.replace(ROOT/'关键实验.html')
    print('memo,html,final',len(out),len(page),final)
