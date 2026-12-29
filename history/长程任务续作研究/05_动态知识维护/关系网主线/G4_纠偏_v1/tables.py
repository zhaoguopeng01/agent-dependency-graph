"""Deterministic scorecard built from raw outputs and anonymous rulings."""
from blind import *
def make_table():
    out=read(ROOT/'outcomes.json')
    q=read(ROOT/'usage_totals.json')
    titles=['试样首期','转为日常','重新指定','测试零点','当前百分比','约定时刻','首次审核','新增统计','新规计时','开票','取消','重开','通过','候选路径冲突','关票与授权']
    def points(row):return '通过' if row['passed'] else '未过'
    def cell(k,a):
        stem=f'batches/{k:02d}/{a}'
        file=ROOT/stem/'receipt.json'
        if not file.exists():
            n=read(ROOT/stem/'maintain/usage.json')
            return f'[超限](batches/{k:02d}/stop.json)|{n["input"]+n["output"]:,}|0'
        n=read(file)
        return f'[{points(out["primary"][str(k)][a])}]({stem}/body.md)|{n["maint"]:,}|{n["use"]:,}'
    lines=['# 逐次成绩与费用','',
        'F 为全档直接接手，G 为 G4-rc3 主试。列中均为实际输入加输出词元。F 不调用维护器。首期共用记录列一次。交付列可查看原稿。超限没有接手成本，维护成本仍全数保留。','',
        '|序号|对象与时点|F 交付|F 维护|F 使用|G 交付|G 维护|G 使用|',
        '|---|---|---|---:|---:|---|---:|---:|']
    for k,(c,t) in enumerate(TASKS,1):
        label='T6' if k==1 else c
        lines.append(f'|{k}|{label} · {titles[k-1]}|{cell(k,"F")}|{cell(k,"G")}|')
    lines+=['','## 维护限制单列回查','','|时点|原输出词元及条数|限长后词元及条数|维护|使用|修订交付|','|---|---|---|---:|---:|---|']
    for s,d in out['compact'].items():
        f='bounded' if s=='9' else 'batches/'+s+'/bounded'
        u=q['compact'] if s=='9' else q['extra_compact'][s]
        e=next(b for b in read(ROOT/'metrics.json')['bounded'] if str(b['k'])==s)
        lines.append(f'|{s}|{e["primary"][0]} · {e["primary"][1]}|{e["bounded"][0]} · {e["bounded"][1]}|{u["maint"]:,}|{u["use"]:,}|[{points(d)}]({f}/body.md)|')
    lines+=['','## 匿名核查与定位','',
            '编号先在组别表定位，再按同一编号查看匿名件及判定。超限没有匿名正文，相应位置的 compact 只作修订评估。','']
    for key,name in [('first','试样'),('second','短文'),('science','科研'),('parent','连续发布'),('remaining','其余发布'),('repair','指代诊断'),('carry','替换前态')]:
        lines.append(f'- {name}　[匿名件](review/{key}-blind.json) · [组别表](review/{key}-mapping.json) · [判定](review/{key}-judge.json)')
    return '\n'.join(lines)+'\n'
if __name__=='__main__':
    with (ROOT/'02_逐次结果.md').open('x') as f:f.write(make_table())
