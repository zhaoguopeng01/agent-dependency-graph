"""Readable copies of source selection, evidence, handoff text, references and actual bills."""
from execute import *
def write(name,lines,save):
    p=X/name
    data='\n'.join(lines)+'\n'
    if save and not p.exists():p.write_text(data)
    assert p.read_text()==data
def render(save):
    ss=g.read(X/'verdict.json')['rows']
    tree=g.read(X/'audit/paths.json')
    meta={u:m for b in t.originals() for u,m in b['meta'].items()}
    def link(k):
        if k not in meta:return k+'（未核回）'
        orig='C_P2_Django_v1' if k[0]!='3'else 'C_P2_Django_T3_v1'
        return f"[{k}](../{orig}/sources/T{k[0]}/{meta[k]['loc']})"
    for a,name in [('U','上期引用清单'),('G','变化路径与关系反查')]:
        r=ss[a];ev=r['assessment']
        record=g.read(folder(a)/'result.json')
        selection=g.read(folder(a)/'selection.json');z=record['answer']
        body=[f'# {a} · {name}','',f'[本期结论](00_阶段结论.md) · [选材与互认记录](runs/{a}/T3/G3/selection.json) · [程序原始结果](runs/{a}/T3/G3/result.json) · [实际交接](runs/{a}/T3/G3/reader/request.json)','',
              '## 双评复核','',ev['decision'],'',ev['reason'],'',ev['citation'],'']
        body+=['- '+q for q in ev['distortions']]
        body+=['','| 对象 | 分支期限 | 配置 | 调用 | 生产 | 测试 | 封装 | 留守补丁 | 条件一 | 条件二 |','|---|---|---|---|---|---|---|---|---|---|']
        for key,tag in [('V','交接包'),('A','正文')]:
            body+=['| '+' | '.join([tag]+['通过'if yes else '缺失' for yes in ev[key]]+ev['supp'+key])+' |']
        body+=['','## 委托','',selection['packet']['goal'],'','## 证据流向','',
               '行内链接打开文档原件。D 为实际随包的摘录编号，期次表示文档到达时间。公告所述版本与到达时的手册版本分别记录。表中列出所有预取旧件和送达的新件。','',
               '| 编号 | 快照 | 材料所述版本 | 维护输入 | 交接 | 出处序号 |','|---|---|---|---|---|---|']
        for k in sorted(set(r['prefetch']+r['sent'])):
            node=tree['nodes'][meta[k]['src']]
            origin='本期'if k[0]=='3' else ('新增预取'if k in r['extra_prefetch']else '上期引用')
            cited='、'.join(str(i)for i,d in enumerate(z['sources'],1)if k in d['refs'])
            body+=['| '+' | '.join([link(k),node['snapshot'],node['subject'],origin,'送达'if k in r['sent']else '—',cited or '—'])+' |']
        body+=['','## 交接说明原文','','~~~~text',selection['packet']['note'],'~~~~','',
            '## 成稿原文','',z['body'],'','## 编辑出处原文','']
        for j,src in enumerate(z['sources'],1):
            body.append(f"{j}. {src['claim']}　{src['location']}　"+'、'.join(link(k) for k in src['refs']))
        body+=['','## 调用记录','','| 阶段 | 输入 | 输出 | 其中推理 | 其中缓存 | 总词元 | 服务秒数 |','|---|---:|---:|---:|---:|---:|---:|']
        for bill in record['bills']:
            body.append(f"| {bill['part']} | {bill['input']:,} | {bill['output']:,} | {bill['reason']:,} | {bill['cached']:,} | {t.cap([bill]):,} | {bill['wall']:.2f} |")
        body+=['',f"有效交接包 {r['packet']:,} 词元，结构化成稿含出处 {r['body']:,} 词元。两次调用共 {r['total']:,} 词元。"]
        write(f'原稿_{a}.md',body,save)
if __name__=='__main__':render('--build'in sys.argv)
