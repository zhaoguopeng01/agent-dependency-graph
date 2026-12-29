from pathlib import Path
import json
b=Path(__file__).resolve().parents[1];get=lambda name:json.loads((b/'logs'/name).read_bytes())
comp=get('comparison6.json');cost=get('cost-live-6.json');foot=get('footprint6.json')
rep=get('repeat6.json')
text=['# G5.5 六期逐项计量','',
'按 [执行前约定](../task/设计.md) 和 [审核分工](审核分工.md) 统计。每期是同一项目的一次交接。所有数字均保留首次原稿。','',
'## 跨期语义判断','','|期|原件|本期 G 稿行|有声明|声明区间|旧稿需改命中/参考|行动相同/复核|行动与依据均相同|第二轮条数|列入重点处理|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for row in comp['stages']+[dict(comp['totals'],phase='合计',files='—')]:
 p=row['phase'];s=f"|{p}|{row['files']}|{row['rows']}|{row['declared']}|{row['referred']}|"
 if p==1:s+='—|—|—|—|—|'
 else:s+='{change_found}/{explicit_change}|{same_action}/{reviewed}|{same_both}|{items_round2}|{followup}|'.format(**row)
 text.append(s)
text+=['','行动相同按原复核单位和独立主判逐条计。下文的每处不一致都已留在分母。行动维持但补强依据按同一行动计。待查按实际判断计。部分更新是组内拟稿范围的扩大，行动不一致不直接计作交付失败。重点处理数取自 G 的 review 队列。冷启动没有上期稿。','',
'|期|行动不一致的旧行|仅依据分类不同的旧行|参考判读|逐条对照|','|---|---|---|---|---|']
for i in range(2,7):
 delta=get(f'delta{i}.json')
 miss='、'.join(str(x['line']) for x in delta if not x['decision'])
 bias='、'.join(str(x['line']) for x in delta if x['decision'] and not x['same'])
 text.append(f'|T{i}|{miss or "无"}|{bias or "无"}|[主判](truth{i}.md)|[对照](delta{i}.json)|')
text+=['','## 运行成本','','单位为可见任务数据词元。按实际请求的工具返回、查询参数及答复文件计。秒数从该组当期宿主启动到交付落盘，包含调度、等待和复核，不含批间监督及评分。两组并行，不能把两组秒数相加当作实际经过时间。','',
'|期|G 行动|G 依据|G 作者|G 合计|R 合计|G / R|G 秒|R 秒|G 状态字节|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for i,s in enumerate(comp['stages']+[dict(comp['totals'],phase='合计')]):
 secs=lambda a:round(sum(r['wall'] for r in cost[a]) if i==6 else cost[a][i]['wall'],2)
 st=cost['G'][i]['state_bytes'] if i<6 else '—'
 text.append('|{phase}|{action:,}|{basis:,}|{author:,}|{G:,}|{R:,}|'.format(**s)+f"{s['G']/s['R']:.2f}|{secs('G')}|{secs('R')}|{st}|")
text+=['','G 状态为磁盘当期累计字节，含原文、工作副本及保存历史，不能全部归为图结构。R 仅用公用档案和本组交付稿。公用原件、逐期稿与回执均可查。','',
'|方法|角色数|查询次数|工具返回|查询参数|答稿|宿主主进程 CPU 秒|累计交付稿字节|各角色可查输入包共计字节|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for a,z in cost.items():
 roles=[v for r in z for v in r['roles'].values()]
 tot=lambda k:sum(v[k] for v in roles)
 text.append(f"|{a}|{len(roles)}|{tot('requests')}|{tot('read_tokens'):,}|{tot('query_tokens'):,}|{tot('answer_tokens'):,}|{sum(r['cpu'] for r in z):.3f}|{z[-1]['deliver_bytes']:,}|{tot('input_file_bytes'):,}|")
text+=['','资料包按文件序列化字节另计，不能再加进实际调阅量。主进程不含另起的 reader 进程、模型推理或准备工作。另有四个预检模型角色，其可见量见 [预检](cost-pre-2.json)。独立判读、评分、程序开发、监督、平台调度、系统提示、模型内部推理和缓存计费不在被测系统口径中。平台真实消耗及货币费用没有完整读数。','',
'## 重复调阅诊断','','前两列统计不同角色通过 doc 或 find 查询的原件正文去重行数，按同一通报号和行号计，剔除标题与空行。后三列按同一个角色内部调阅完全相同的非 doc 返回及同文原件行估算，细节见脚本。尤其在工具界面截断时，不能据此认为所有重复量均可消除。','',
'|期|依据轮与行动轮重合行/依据轮|作者与复核轮重合行/作者|G 行动轮内重复量|G 各角色内重复量合计|R 角色内重复量|','|---|---:|---:|---:|---:|---:|']
for i,z in enumerate(foot):
 volume=lambda m:sum(m[k] for k in ('repeat_tokens_non_doc','doc_repeated_tokens'))
 dup=lambda a:sum(map(volume,rep[a][i].values()))
 text.append('|{stage}|{basis_seen_in_action}/{basis}|{author_seen_in_review}/{write}|'.format(**z).replace('|0/0|','|—|')+f"|{volume(rep['G'][i]['action']) if i else 0:,}|{dup('G'):,}|{dup('R'):,}|".lstrip('|'))
text+=['','[原始计量](cost-live-6.json) · [跨角色重叠](footprint6.json) · [角色内重复](repeat6.json) · [分批复查](分批复查.md)']
(b/'logs/计量与判读.md').write_text('\n'.join(text)+'\n')
