"""Present the fixed maintenance response, edited branch and real reader with links to every source."""
from branch import *
def render(build=False):
    stats=g.read(R/'audit/case.json');decision=g.read(R/'verdict.json')
    q=g.read(R/'qualification.json')
    proof=g.read(R/'audit/branch_proof.json')
    result=g.read(ARM/'result.json')
    answer=result['answer'];state=result['state'];packet=state['packet']
    meta={k:z for b in t.originals()for k,z in b['meta'].items()}
    def link(k):
        if k not in meta:return k+'（未找到）'
        base='../C_P2_Django_T3_v1' if k[0]=='3' else '../C_P2_Django_v1'
        return f"[{k}]({base}/sources/T{k[0]}/{meta[k]['loc']})"
    def show(keys):return '、'.join(link(x)for x in keys) or '无'
    val=decision['assessment']
    lines=['# 独立副本交接和成稿原文','','[结论](00_阶段结论.md) · [原始请求及回执](runs/T3/G3/result.json) · [原始及修正选择](audit/branch_proof.json) · [双评甲](reviews/left.json) · [双评乙](reviews/right.json) · [复核](reviews/final.json)','',
           '## 本期委托','',packet['goal'],'','## 验收','',val['decision'],'',val['reason'],'',val['citation'],'',
           '| 对象 | 时效分支 | 配置 | 调用 | 生产 | 测试 | 封装 | 补丁 | 文件覆盖 | 后端条件 |','|---|---|---|---|---|---|---|---|---|---|']
    for k,title in [('V','包'),('A','稿')]:
        lines.append('| '+' | '.join([title]+['通过' if y else '未通过'for y in val[k]]+val['supp'+k])+' |')
    lines+=['']+['- '+s for s in val['distortions']]
    lines+=['','## 包内原件','','链接指向对应日期下的完整文件。撰稿人收到的 D 段落以[实际请求](runs/T3/G3/reader/request.json)为准。下表的行号沿用原件定位。','',
            '| 证据 | 来源 | 实交行范围 | 关联事项 | 自报采用 | 出处序号 |','|---|---|---|---|---|---|']
    import re
    for d in packet['docs']:
        uid=d['id']
        hits=[i['key'] for i in proof['canonical']['items'] if uid in v.reference(i)]
        ranges=re.findall('^L[0-9]+-[0-9]+$',d['text'],re.M)
        cites=[str(j) for j,z in enumerate(answer['sources'],1)if uid in z['refs']]
        lines.append('| '+' | '.join([link(uid),d['file'],'、'.join(ranges)or'整件','、'.join(hits),'是' if uid in answer['used'] else '否','、'.join(cites) or '无'])+' |')
    lines+=['','## 交接说明原文','','~~~~text',packet['note'],'~~~~','','## 通知正文原文','',answer['body'],'','## 原稿自列依据','']
    for j,z in enumerate(answer['sources'],1):
        lines.append(f"{j}. {z['claim']}　{z['location']}　{show(z['refs'])}")
    lines+=['','## 逐步用量','','| 步骤 | 输入 | 输出 | 合计 | 其中缓存 | 其中推理 |','|---|---:|---:|---:|---:|---:|']
    for label,bill in zip(['首次维护，原回执','撰稿，新会话'],result['bills']):
        lines.append(f"| {label} | {bill['input']:,} | {bill['output']:,} | {t.cap([bill]):,} | {bill['cached']:,} | {bill['reason']:,} |")
    lines+=['',f"分支共 {stats['this_branch']:,} 词元，本次实际新增 {stats['fresh_reader']:,}。重选未触发，原失败轨迹仍单独保留。"]
    path=R/'03_交接与原稿.md';data='\n'.join(lines)+'\n'
    if build and not path.exists():path.write_text(data)
    assert path.read_text()==data
if __name__=='__main__':render('--build'in sys.argv)
