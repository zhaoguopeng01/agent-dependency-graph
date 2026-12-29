"""Build readable evidence trails from the frozen observations. Never executes a model or its examples."""
from decide3 import *
LABEL=dict(B3='强台账',B4='StateMem 适配',G2='原关系网',G3='改进关系网')
def names(xs):return '、'.join(xs) or '无'
def amount(n):return f'{n:,}' if n is not None else '—'
def yn(ok):return '通过' if ok else '未通过'
def export(save):
    roll=[g.read((V2 if j<3 else ROOT)/f'ratings_{j}.json')['rows'] for j in (1,2,3)]
    archive={x['id']:x for b in originals() for typ in ['docs','raw'] for x in b[typ]}
    meta={k:v for b in originals() for k,v in b['meta'].items()}
    def source(k):
        base='../' if k[0]=='3' else '../../C_P2_Django_v1/'
        return f"[{k}]({base}sources/T{k[0]}/{meta[k]['loc']})" if k in meta else k+'（未核回）'
    def emit(name,lines):
        f=ROOT/'逐组核查'/name
        if save and not f.exists():
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_text('\n'.join(lines)+'\n')
        assert f.read_text()=='\n'.join(lines)+'\n'
    lines=['# T3 四组原始记录及成本','','[结论](../00_阶段结论.md) · [验收记录](../ratings_3.json) · [匿名包](../blind/T3.json) · [评审甲](../reviews/T3_left.json) · [评审乙](../reviews/T3_right.json)','',g.read(ROOT/'assignment.json'),'',
           '| 方法 | 维护含重选 | 接手 | 本期合计 | 本期交接 | 本期成稿 | 三期总词元 | 三期双通过 |',
           '|---|---:|---:|---:|---|---|---:|---:|']
    out={}
    for x in roll[-1]:
        a=x['arm']
        allx=[next(n for n in period if n['arm']==a) for period in roll]
        sums={k:sum(n[k] for n in allx) for k in ['maint','reader','total','joint','V','A','calls','input','output','cached']}
        assert sums['reader']+sums['maint']==sums['total']==sums['input']+sums['output']
        out[a]=sums
        lines.append(f"| [{a} {LABEL[a]}](T3_{a}.md) | {x['maint']:,} | {x['reader']:,} | {x['total']:,} | {yn(x['V'])} | {yn(x['A'])} | {sums['total']:,} | {sums['joint']}/3 |")
        res=g.read(RUN/f'T3/{a}/result.json')
        ans=res['answer'];s=res['state'];pkt=s['packet'] if s else None
        ev=x['assessment']
        body=[f"# {a} {LABEL[a]} · 第三期",'','[四组对照](T3.md) · [原始结果](../runs/T3/'+a+'/result.json) · [事前标准](../hidden/grade.md)','',
              f"交接{yn(x['V'])}，成稿{yn(x['A'])}。程序状态为 {x['issue'] or '已提交'}。匿名号 {x['code']}。",'',
              '## 核查结论','',ev['decision'],'',ev['reason'],'',ev['citation'],'']
        body+=['- '+q for q in ev['distortions']]
        body+=['','| 评定 | C1 | C2 | C3 | C4 | C5 | C6 | C7 | 其他关键项 | 覆盖选项 | 条件补丁 |','|---|---|---|---|---|---|---|---|---|---|---|']
        for tt in ('V','A'):
            body.append('| '+' | '.join([('候选包语义' if tt=='V' else '成稿')]+[yn(vv) for vv in ev[tt]+[ev['extra'+tt]]]+ev['supp'+tt])+' |')
        body+=['','有候选包不等于送达，缺稿按规则七项记否，其他关键项只记录额外错误。','',
               '## 从维护到接手','',
               f"初选 {amount(x['initial'])}，末选 {amount(x['final'])}，上限 16,384。成稿含出处 {amount(x['body'])}，上限 4,096。共耗 {x['total']:,}，上限 128,000。",'',
               f"维护过程实际调入或预取的旧原件为 {names(x['old_read'])}。正式送达的旧件为 {names(x['old_sent'])}。自报使用 {names(x['old_used'])}，列明引用 {names(x['old_cited'])}。旧台账文字与目录不计原件。",'']
        ids=set(x['before']+x['selected']+x['old_read'])
        if a=='G3':
            identity=g.read(ROOT/'identity.json')
            body+=['两次候选包均为自动回退全档，均未送达。为避免把回退误记为选件，下表只列预取和模型意向，详见[离线诊断](../identity.json)。','']
            first,last=[q['intended_ids'] for q in identity['steps'].values()]
            ids=set(first+last+x['old_read'])
        else:first,last=x['before'],x['selected']
        body+=['编号链接指向相应时点的原件。D 代表带行号的摘录，F 代表全文。','',
               '| 编号 | 文件 | 初选 | 末选 | 自报使用 |','|---|---|---|---|---|']
        for k in sorted(ids):
            cols=['是' if k in z else '—' for z in [first,last,x['used']]]
            body.append('| '+' | '.join([source(k),archive[k]['file']]+cols)+' |')
        body+=['','## 候选交接说明原文','','~~~~text',(pkt['note'] or '（空）') if pkt else '无包','~~~~','',
               '## 通知原文','',ans['body'] if ans else '无稿。','','## 接手者提供的出处','']
        for z in (ans or {}).get('sources',[]):body.append('- '+z['claim']+'　'+z['location']+'　'+'、'.join(source(k) for k in z['refs']))
        body+=['','## 逐次回执','','| 步骤 | 输入 | 输出 | 其中推理 | 其中缓存输入 | 累计 | 服务秒数 |','|---|---:|---:|---:|---:|---:|---:|']
        running=0
        for f in res['bills']:
            running+=f['input']+f['output']
            body.append(f"| {f['part']} | {f['input']:,} | {f['output']:,} | {f['reason']:,} | {f['cached']:,} | {running:,} | {f['wall']:.2f} |")
        assert running==x['total']
        emit('T3_'+a+'.md',body)
    lines+=['','合计含失败投入。接手为零表示没有送写，不能据此认为该方法更省。点击方法名称可查交接、原稿、出处、实际调用。']
    emit('T3.md',lines)
    stable(ROOT/'cumulative.json',out,save)
    print(out)

if __name__=='__main__':export('--build' in sys.argv)
