from out4 import *
def report():
    g=grade()
    m=read(P/'metrics.json')
    names=['试样共同起点','恢复日常','再次预演','测试零点','站点编排','钥匙通知','科研审核','科研增量','复现短令','发布开票','发布取消','同名重开','表决通过','候选路径','关票权限']
    def cell(k,a):
        y=g['rows'][str(k)][a]
        result='过' if y['passed'] else '未过'
        return f"[{result} · {read(saved(k,a))['bill']['count']:,}](runs/{k}/{a}.json)"
    lines=['# 逐时点核对','','数字为每种方法单独运行的等价用量。点击成绩可看该组真实前稿、原件、附注、写作结果及账单。成稿在 work.body。F 来自上轮已核实的相同请求，S 为直接主题复核，G 为 G4-rc4。共用答卷只计一笔实际调用。','',
      '|序号|任务|F 全档|S 直接复核|G 关系扩展|S、G 同一回答|','|---|---|---|---|---|---|']
    for k in range(1,16):
        lines.append(f"|{k}|{names[k-1]}|"+'|'.join(cell(k,a) for a in ARM)+'|'+('是' if m['identity'][str(k)]['same'] else '否')+'|')
    lines+=['','## 同一前稿接续诊断','','沿用两种已经生成的真实首稿。每个格子只执行一次，这四个条件未进入主试分母。','',
           '|首稿|续作|F|S|G|','|---|---|---|---|---|']
    for k in BATCH['carry']:
        label='省略参数' if k.startswith('wrong') else '按原工作默认要求修订'
        lines.append(f'|{label}|{names[ident(k)-1]}|'+'|'.join(cell(k,a) for a in ARM)+'|')
    lines+=['','## 接续时点的选择性','','按同一份 G 真实上稿比较直接匹配和一跳扩展。每处按字符区间去重。送出仅指额外突出的位置，所有原件和整份旧稿均仍可见。','',
       '|时点|上稿分段|同稿直接命中|扩展后命中|突出位置数|提示条数|','|---|---:|---:|---:|---:|---:|']
    for r in m['rows']:
        if r['arm']=='G' and r['k'] in (2,3,8,9,11,12,13):
            lines.append('|'+ '|'.join(map(str,[r['k'],r['upper'],r['flagged']-len(r['expanded']),r['flagged'],r['sent'],r['cues']]))+'|')
    lines+=['','## 分批匿名评审','','评审只见本组当期材料、真实旧稿、成稿和事先判据。受材料文风影响仍可能猜到组别。以下为子智能体判读，不是独立人类评审。','']
    for k,t in zip([*BATCH,'switch','roles'],['试样','旧稿接续','科研三期','发布四期','关票授权','误伤回归','科研交换上稿','行动权限修订']):
        lines.append(f'- {t}　[匿名材料](review/{k}.json) · [编号表](review/{k}.key.json) · [判读](review/{k}.judge.json)')
    lines+=['','T6 日常的[历史口径校准](review/preview.calibration.json)按[原评价说明](../G4_纠偏_v1/review/一批检查.md)执行。科研交换的编号表首字母为上稿来源、次字母为当前方法。主试结果不因交换试验或修订稿改变。']
    return '\n'.join(lines)+'\n'
if __name__=='__main__':
    with (P/'02_逐次结果.md').open('x') as f:f.write(report())
