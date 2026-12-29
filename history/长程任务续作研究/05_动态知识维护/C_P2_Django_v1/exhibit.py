"""Export human-readable receipts from verbatim answers; never fed into the experiment."""
from assess import *
NAMES=dict(B3='强台账',B4='StateMem',G0='原型关系网',G2='原关系网',G3='改进关系网')
def doc(path,rows,save):
    val='\n'.join(rows)+'\n'
    if save and not path.exists():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(val)
    assert path.read_text()==val
def exhibit(i,save):
    idx={k:v for t in range(1,i+1)for k,v in g.read(P/'inputs'/f'T{t}.json')['meta'].items()}
    overview=g.read(P/f'ratings_{i}.json')['rows']
    scores=g.read(S/f'ratings_{i}.json')['rows']
    log=g.read(P/f'trace_{i}.json')['arms']
    summary=[f'# T{i} 接续记录','','[返回核查首页](../00_阶段结论.md)','','## 当期委托','',g.read(P/'inputs'/f'T{i}.json')['goal'],'',
        '每条记录的通知、原件编号、交接附注和来源主张保留生成时原文。超限候选包的补充成文不计入原预算成绩。','',
        '| 方法 | 候选包词元 | 维护词元 | 原协议成文词元 | 诊断新增词元 | 诊断成稿 |','|---|---:|---:|---:|---:|---|']
    def src(k):
        if k not in idx:return k+'（编号未核回）'
        return f'[{k}](../sources/T{k[0]}/{idx[k]["loc"]})'
    for row in overview:
        a=row['arm'];z=next(x for x in scores if x['arm']==a)
        f=RUN/f'T{i}'/a/'result.json';base=g.read(f);st=base['state']
        u=S/f'T{i}'/a/'result.json';extra=g.read(u)
        r=extra['answer'];t=log[a]
        kind={'supplement':'超限原包追加诊断','reuse':'直接复用原协议成稿','no_candidate':('因执行预算中止，无正式包'if not st else'主动停写，无成稿')}[extra['kind']]
        result='通过'if z['score']else'未通过'
        mark=(f"{row['packet']:,}"if row['packet']is not None else '无')
        if row['issue']=='hold':mark+='（停写材料）'
        if not st:st=dict(packet=dict(docs=[],note='（执行超限，未正式组包。复原件另存为 residual_B4.json，未送写。）'))
        summary.append(f"| [{a} {NAMES[a]}](T{i}_{a}.md) | {mark} | {row['maint']:,} | {row['reader']:,} | {z['amount']:,} | {result if r else '未送写'} |")
        lines=[f"# T{i}　{a} {NAMES[a]}",'',f'[同期汇总](T{i}.md) · [原始交接记录](../{f.relative_to(P)}) · [成文回执](../{u.relative_to(P)})','',
            f"**{kind}，交付{result}。** 原预算状态为 {row['issue']or'已提交'}。",'',
            '## 核查结论','',row['assessment']['reason'],'',row['assessment']['citation'],'',z['detail']['reason'],'',z['detail']['citation'],'',
            '## 生成的通知原文','',r['body']if r else '无成文。','','## 接手者另列的出处','']
        for claim in (r or {}).get('sources',[]):
            lines.extend(['- '+claim['claim']+'　'+claim['location']+'　'+'、'.join(src(x)for x in claim['refs'])])
        lines+=['',('## 停写时保留的争议材料' if row['issue']=='hold'else '## 实际选件'),'',f"维护时可见的上期原件编号为 {'、'.join(src(x)for x in t['old_read'])or'无'}。包内或停写记录中的早期编号为 {'、'.join(src(x)for x in t['old_candidate'])or'无'}。",'',
            '| 定位 | 原件文件 | 交接条目词元 | 接手者列为采用 |','|---|---|---:|---|']
        for d in st['packet']['docs']:
            x=d['id'];used='是' if x in (r or {}).get('used',[])else '否'
            lines.append(f"| {src(x)} | {d['file']} | {count(d['text']):,} | {used} |")
        lines+=['','## 交接附注或停写理由原文','','~~~~text',st['packet']['note']or'（空）','~~~~','','## 分次开销','','| 调用 | 输入 | 输出 | 其中推理 | 缓存 | 服务秒数 |','|---|---:|---:|---:|---:|---:|']
        for part,fees in [('主流程',base['bills']),('诊断',extra['bills'])]:
            for b in fees:
                lines.append(f"| {part} {b['part']} | {b['input']:,} | {b['output']:,} | {b['reason']:,} | {b['cached']:,} | {b['wall']:.2f} |")
        doc(P/'逐组记录'/f'T{i}_{a}.md',lines,save)
    doc(P/'逐组记录'/f'T{i}.md',summary,save)
if __name__=='__main__':
    for i in [1,2]:exhibit(i,'--build'in sys.argv)
