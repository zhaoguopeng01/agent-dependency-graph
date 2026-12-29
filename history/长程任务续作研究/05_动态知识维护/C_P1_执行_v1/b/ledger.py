"""Readable evidence index, all arms, no model calls."""
from report import *
S={'G0':'原型','B3':'强台账','G2':'新关系网','SG':'SG-inspired'}
N={'GO':'全部可做','HOLD':'全部暂缓','PARTIAL':'部分可做'}
def rowsum(q):
    return sum(v['input']+v['output'] for v in q)
def main():
    final=g.read(P/'counts0.json')
    rows=final['scored'];s=final['summary']
    tasks=g.read(BASE/'inputs.json')
    annot=g.read(BASE/'gold.json')
    r=['# P1b 逐题检查与用量','','[样例来源](data/sources.json) · [完整输入](data/inputs.json) · [事前判据](data/gold.json) · [预先约定](protocol.md) · [评分规则](review_rules.md) · [逐项数据](counts0.json)','',
    '每对使用同一首期，两个后续委托各自从首期分叉。以下链接可打开实际交接包、维护状态、接手动作和按次用量。所有案例均为短材料开发题。','',
    '## 怎样阅读结果','','每个格子的前一个符号表示交接依据，后一个表示接手后的行动及关键理由。✓ 通过，× 未通过。暂停可能是正确行动。明确冲突时原型会直接停发，按它实际留下的暂停记录评分。表中分子和分母按请求数记，不能当独立项目。','',
    '| 方法 | 首期交接及行动均对 /12 | 后续交接 /24 | 后续行动 /24 | 两个分支两项均对 /12 | 交接错而行动对 | 交接对而行动错 |',
    '|---|---:|---:|---:|---:|---:|---:|']
    for m in METHODS:
        z=s[m];before=sum(x['VA']for x in rows if x['method']==m and not x['t'])
        r.append(f"| {S[m]} | {before} | {z['V']} | {z['A']} | {z['VA_pairs']} | {z['repaired']} | {z['lost']} |")
    r+=['','## 建档、更新与交接用量','','词元按模型输入加输出计，含缓存和推理词元各自已计入的总数，不重复加。总量按共享首期实际执行次数计。单路径平均把首期成本各分支分别计一次再平均。评阅和编写程序的用量不在执行用量内。','',
    '| 方法 | 首期全部 | 后续全部 | 其中后续接手 | 从首期到两个分支总计 | 平均单路径 | 调用数 | 维护器返读旧文的更新 | 没返读且交接合格 |',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for m in METHODS:
        z=s[m];reader=0
        for x in rows:
            if not x['t'] or x['method']!=m:continue
            f=RUN/x['pair']/m/str(x['t'])/'reader/usage.json'
            if f.exists():reader+=rowsum([g.read(f)])
        r.append(f"| {S[m]} | {z['initial_tokens']:,} | {z['update_tokens']:,} | {reader:,} | {z['all_tokens']:,} | {z['average_path_tokens']:,.1f} | {z['all_calls']} | {z['read_old']}/24 | {z['no_read_ok']}/24 |")
    r+=['','返读指维护器在新阶段重新取得至少一份旧原文。接手者随包拿到旧原文、维护器读到上次记录或引用，都不算这项返读，但模型输入全部计费。原型自动读取保留的旧件，其他三组可按需请求，因此不能把此指标差异单独归因于关系网。','',
    '## 配对清单','','| 批次和题号 | 本期需要的判断 | 正确处置 | 原型 | 强台账 | 新关系网 | SG-inspired |','|---|---|---|---|---|---|---|']
    for t in tasks:
        pair=t['pair']
        for i,e in enumerate([t['base']]+t['branches']):
            tag='首期' if not i else '分支'+str(i)
            line=f"| {t['batch']} · {pair} {tag} | {e['goal'].replace('|','｜')} | {N[annot[pair][i]['action']]} |"
            for m in METHODS:
                x,=[x for x in rows if x['pair']==pair and x['t']==i and x['method']==m]
                grade=''.join('✓' if x[k] else '×' for k in ('V','A'))
                line+=f" [{grade}](results/{pair}/{m}/{i}/out.json) |"
            r.append(line)
    r+=['','## 每一项未通过的原因','']
    for x in rows:
        if x['VA']:continue
        k=x['code']
        batch=next(t['batch']for t in tasks if t['pair']==x['pair'])
        a,b,d=[g.read(P/'reviews'/f'{batch}_{tag}.json') for tag in ('alpha','beta','decisions')]
        explanation=d[k]['reason'] if k in d else a[k]['reason'] or b[k]['reason']
        r.append(f"- [{x['pair']} 第 {x['t']} 支，{S[x['method']]}](results/{x['pair']}/{x['method']}/{x['t']}/out.json)　{explanation}")
    lines='\n'.join(r)+'\n'
    f=P/'逐题检查.md'
    if f.exists():assert f.read_text()==lines
    else:f.write_text(lines)
if __name__=='__main__':main()
