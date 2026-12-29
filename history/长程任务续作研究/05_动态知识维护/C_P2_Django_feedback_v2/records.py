"""Human-readable case records and matched cost tables. No generation."""
from decide import *
LABEL=dict(B3='强台账',B4='StateMem 适配',G2='原关系网',G3='改进关系网')
def showid(q):
    return '、'.join(q)or'无'
def amount(x):
    return f'{x:,}' if x is not None else '—'
def ok(x):return '通过'if x else'未通过'
def write(p,lines,save):
    p=ROOT/'逐组核查'/p
    val='\n'.join(lines)+'\n'
    if save and not p.exists():
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(val)
    assert p.read_text()==val,p
def export(i,save):
    tag=f'T{i}'
    roll=g.read(ROOT/f'ratings_{i}.json')['rows']
    prior=g.read(ROOT/'prior.json')
    archive={x['id']:x for j in range(1,i+1)for group in ['raw','docs']for x in g.read(V1/f'inputs/T{j}.json')[group]}
    meta={k:v for j in range(1,i+1)for k,v in g.read(V1/f'inputs/T{j}.json')['meta'].items()}
    def src(k):
        return f'[{k}](../../C_P2_Django_v1/sources/T{k[0]}/{meta[k]["loc"]})' if k in meta else k+'（未核回）'
    lines=[f'# {tag} 四组主记录','','[本轮首页](../00_阶段结论.md) · [评分原件](../ratings_'+str(i)+'.json)','','## 当期委托','',g.read(V1/f'inputs/{tag}.json')['goal'],'','## 交接和通知','','| 方法 | 上轮包长 | 本轮初选 | 本轮末选 | 主交接 | 可发通知 |','|---|---:|---:|---:|---|---|']
    for x in roll:
        a=x['arm'];y=prior['main'][tag][a]
        lines.append(f"| [{a} {LABEL[a]}]({tag}_{a}.md) | {amount(y['packet'])} | {amount(x['initial'])} | {amount(x['final'])} | {ok(x['V'])} | {ok(x['A'])} |")
        path=RUN/tag/a/'result.json'
        res=g.read(path)
        ans=res['answer']
        s=res['state']
        pkt=s['packet']if s else None
        v=x['assessment']
        body=[f"# {tag} · {a} {LABEL[a]}",'',f'[时点汇总]({tag}.md) · [原始状态、选择和回执](../runs/{tag}/{a}/result.json)','',
          f"交接{ok(x['V'])}，成稿{ok(x['A'])}。程序状态为 {x['issue'] or '已交付'}。",'',
          '## 核查结论','',v['decision'],'',v['reason'],'',v['citation'],'']
        body+=['- '+item for item in v['distortions']]
        body+=['','## 预算与选件','',f"本轮初选 {amount(x['initial'])}，末选 {amount(x['final'])}，上限 16,384。接手输出 {amount(x['body'])}，上限 4,096。全部执行 {amount(x['total'])}，上限 128,000。",'',
          f"撤下的编号为 {showid(x['removed'])}。新增的编号为 {showid(x['added'])}。",'',
          f"上期原件在维护过程中读入 {len(x['old_read'])} 件，正式送达 {len(x['old_sent'])} 件，接手者引用 {len(x['old_cited'])} 件。",'',
          '原件编号链接对应冻结的整份源文件。交接按选中的 F 整件或 D 摘录计算，单件完整序列化长度不含成组时的分隔符。','',
          '| 编号 | 材料 | 单件词元 | 初选 | 末选 | 稿件自报使用 |','|---|---|---:|---|---|---|']
        for k in sorted(set(x['before']+x['selected']+x['old_read'])):
            flags=' | '.join('是'if k in x[t]else'—' for t in ['before','selected','used'])
            body.append(f"| {src(k)} | {archive[k]['file']} | {amount(count(archive[k]))} | {flags} |")
        body+=['','## 交接说明原文','','~~~~text',pkt['note']if pkt else '无交接包。','~~~~','',
          '## 通知原文','',ans['body']if ans else '未成稿。','','## 接手者列出的依据','']
        for z in (ans or {}).get('sources',[]):
            body.append('- '+z['claim']+'　'+z['location']+'　'+'、'.join(src(k)for k in z['refs']))
        body+=['','## 每次模型调用','','| 步骤 | 输入 | 输出 | 其中推理 | 其中缓存输入 | 累计 | 服务秒数 |','|---|---:|---:|---:|---:|---:|---:|']
        spent=0
        for f in res['bills']:
            spent+=f['input']+f['output']
            body.append(f"| {f['part']} | {f['input']:,} | {f['output']:,} | {f['reason']:,} | {f['cached']:,} | {spent:,} | {f['wall']:.2f} |")
        write(f'{tag}_{a}.md',body,save)
    lines+=['','## 执行词元','','| 方法 | 首次选择前后合计 | 重选 | 接手 | 本轮合计 | 上轮主流程 | 上轮另计的诊断 |','|---|---:|---:|---:|---:|---:|---:|']
    for x in roll:
        a=x['arm'];m=prior['main'][tag][a];z=prior['diagnostic'][tag][a]
        lines.append(f"| {a} | {amount(x['initial_cost'])} | {amount(x['reselect'])} | {amount(x['reader'])} | {amount(x['total'])} | {amount(m['total'])} | {amount(z['reader'])} |")
    lines+=['','旧版主流程中无一送达。追加诊断与上轮主成绩严格分列。首选费用包含维护及必要调档，T1 包含建档。']
    write(tag+'.md',lines,save)
if __name__=='__main__':export(int(sys.argv[1]),'--build'in sys.argv)
