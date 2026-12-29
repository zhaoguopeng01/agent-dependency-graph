"""Reader tables generated entirely from frozen records and reviewed annotations."""
from cases3 import *
from statistics import median
def tables():
    a=read(REPORT/'through_T6.json')
    c=read(REPORT/'ledger_T6.json')
    b=read(REPORT/'knowledge_T6.json')
    m=read(REPORT/'paired_T6.json')
    def link(t):return f'[{t}]({t}/核查.md)'
    lines=['# 逐时点知识、行动与成本','',
        '主审表按业务职责汇总。各格分母均为四条交接路线，缺稿仍占分母。无交接另列，原判与主审原因点日期编号可查。','',
        '| 时点 | 对照 | 复现条件 | 验证依据 | 可比性 | 下一步 | 交接全过 | 工单全过 | 同时过 | 无稿对照过 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for s in a['each']:
        t=s['tags'][0]
        H=c['stages'][t]['items']['H']
        n=[H[p].get('ok/supported',0) for p in 'ABCDE']
        lines.append('| '+' | '.join(map(str,[link(t),*n,*[s['totals'][k]for k in ('h','w','joint','no_history')]]))+' |')
    lines.extend(['','## 历史判断如何变成工单','',
        '按 F 自由查档、S 滚动摘要、L 分事项、R 原文重读、N 无交接排列。变化列只针对正式对照及其可比条件。正文行号按换行换算，包括空行。可在[逐条证据](knowledge_T6.json)核对上次交接原话、档案、当前交接和工单。'])
    for t in ORDER:
        r=[f for f in b['rows']if f['tag']==t]
        lines+=['','### '+t+'　'+r[0]['opportunity'],'',r[0]['source']+r[0]['scope'],'',
                '| 路线 | 变化 | 有效知识与行动 | 接手者的具体处理 |',
                '|---|---|---|---|']
        for row in r:lines.append('| '+' | '.join(row[k].replace('|','／') for k in ['method','change','knowledge','consequence'])+' |')
    lines+=['','## 同日工单的开销','',
            '每条路线格子按维护加接手者的实际词元分别列数。最后一列为当日唯一无交接工单。T1 原文重读超过预算，接手者从零恢复，保留两份成本。','',
            '| 时点 | 自由查档 | 滚动摘要 | 分事项 | 原文重读 | 无交接 |','|---|---:|---:|---:|---:|---:|']
    for t in ORDER:
        p=[m['rows'][t+i]['tokens']for i in ROLES]
        lines+=['| '+link(t)+' | '+' | '.join(f'{h:,} + {w:,}'for h,w,n in p)+f' | {p[0][2]:,} |']
    lines+=['','## 同时交付可用工单时的逐对差额','',
            '负数表示比同日无交接少用，正数表示多用。秒数为角色耗时，包含请求和本地执行，排除等候其他角色及评审。查档指令含计算和翻页。不同工单的内容及细度允许不同。','',
            '| 时点 | 路线 | 工单查档指令 | 接手词元差 | 维护加工单词元差 | 接手秒差 | 维护加工单秒差 |',
            '|---|---|---:|---:|---:|---:|---:|']
    for q in c['paired_seconds']:
        if not(q['current_handoff']and q['same_ok']):continue
        t,i=q['tag'],q['method']
        d=m['rows'][t+i]
        lines.append(f"| {t} | {i} | {d['queries'][1]} | {d['executor_minus_cold']:+,} | {d['workflow_minus_cold']:+,} | {q['work_minus_cold']:+.1f} | {q['joint_minus_cold']:+.1f} |")
    lines+=['','## 成本解释对入选条件的敏感性','',
            '每次比较须确实有交接。主分析按两份工单都过，第二行另要求交接也通过。后三行展示替代解释，不替代原判。最后一列按本行所有词元求和后计算相对差额。无交接用量在每条比较重用，不能相加当成实际费用。','',
            '| 条件 | 对数 | 接手更省 | 全程更省 | 接手词元变化 | 全程词元变化 |',
            '|---|---:|---:|---:|---:|---:|']
    for label,ok in [('双方工单都过',lambda q:q['same_ok']),('双方工单和交接都过',lambda q:q['all_ok']),
        ('去掉 T3 这一个高成本无交接时点',lambda q:q['same_ok']and q['tag']!='T3'),
        ('将 T6 无交接按宽读记过',lambda q:q['same_ok']or q['tag']=='T6'),
        ('将 T4 无交接按最严格改动要求记未过',lambda q:q['same_ok']and q['tag']!='T4')]:
        ds=[p for p in c['paired_seconds'] if p['current_handoff'] and ok(p)]
        h,w,n=(sum(p[key]for p in ds)for key in 'HWN')
        lines.append(f"| {label} | {len(ds)} | {sum(p['W']<p['N'] for p in ds)} | {sum(p['H']+p['W']<p['N'] for p in ds)} | {w/n-1:+.1%} | {(h+w)/n-1:+.1%} |")
    lines+=['','[逐项账本](ledger_T6.json) · [同日配对](paired_T6.json) · [六期汇总](through_T6.json) · [补充复核](../补充复核.md)']
    return '\n'.join(lines)+'\n'
if __name__=='__main__':
    target=REPORT/'逐期对照.md'
    content=tables()
    if '--write'in sys.argv:
        with target.open('x',encoding='utf-8')as f:f.write(content)
    need(target.read_text()==content,'report')
    print('table check OK',len(content))
