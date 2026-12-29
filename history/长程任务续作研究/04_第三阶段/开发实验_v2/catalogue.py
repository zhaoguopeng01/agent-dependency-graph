from bridge import *
from pathlib import Path
def build():
    selection=read(ROOT/'selection.json')
    buf=['# 第三阶段 · 来源和交接清单','','以下均为模型运行前冻结的原件事实。各来源基于公开历史构造内部交接岗位，不代表实际组织委托或实际发布、采访。表内数字表示新到登记或整版日程份数，以及旧状态相对本轮需要改变的环境或采访派单数量。没有使用模型表现筛选。','','| 项目 | 上游出处 | 建档及后续时点 | 各轮收件 | 三次需要改动的动作数 |','|---|---|---|---|---|']
    for row in selection:
        code=row['code']
        x=read(ROOT/'cases'/(code+'.json'))
        dates=(', '.join(t[2:] for t in row['cuts']) if code[0]=='S' else '、'.join(t[5:10]+' #'+t.split('第')[-1].split('次')[0] for t in row['cuts']))
        h=row['observations'][0]['url']
        buf.append('| ['+code+'](cases/'+code+'.json) | ['+x['name']+']('+h+') | '+dates+' | '+', '.join(map(str,row['incoming']))+' | '+', '.join(map(str,row['changed_units']))+' |')
    buf+=['','软件日期为 UTC 日末，# 为会务收件的版本序号。同日多版按官网发布顺序逐次接收。软件侧还可查六个初始发布包的 5,703 个普通成员，二进制资料提供大小和摘要。每次继承本组实际生成的文件、历史记录和笔记，当前表未将这些文件计入收件数量。','','| 领域 | 项目数 | 建档加三次交接的动作核验 | 核心动作需变动的续作 | 原状可沿用的续作 |','|---|---:|---:|---:|---:|']
    for typ,title in [('S','软件'),('T','排程')]:
        r=[z for z in selection if z['code'].startswith(typ)]
        changes=[k for z in r for k in z['changed_units']]
        buf.append(f"| {title} | {len(r)} | {sum(4*z['assessed_units'] for z in r)} | {len(changes)-changes.count(0)} | {changes.count(0)} |")
    buf+=['','[冻结候选框](enrollment.json) · [选定项目和原件摘要](selection.json) · [按原始数据复算的行动](assessment/replication.json) · [最终取样规则](取样约定.md) · [相同来源的地址勘误](来源勘误.md)']
    (ROOT/'项目与交接清单.md').write_text('\n'.join(buf)+'\n')
if __name__=='__main__':build()
