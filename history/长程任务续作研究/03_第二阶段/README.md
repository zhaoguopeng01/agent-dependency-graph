# 长程任务续作研究 · 第二阶段

本目录仅包含本研究材料。研究用 GPT 接口在 02_模型接口〔原档〕。三组试验使用不同项目、不同分支和不同验收方法。不能相互拼接样本或把一个项目的多个调用当成独立观察。

**建议首先阅读[第二阶段研究结论](第二阶段研究结论.md)**，再按需查阅[会议组](会议交接实验证据.md)、[修订组](修订历史补充试验.md)和[企业组](enterprise/企业交接验证报告.md)。

## 从哪里开始

| 目的 | 入口 |
|---|---|
| 会议材料的任务、边界和判定 | [预先方案](protocol.md) · [锁定文件](tc.lock.json) · [原件版本](sources.json) · [题目](meta/tasks.json) · [标注位置](judge/tc.json) |
| 检索与交付 | [只读工作区](workspace.py) · [交付程序](agent.py) · [互斥续跑](resume_tc.py) · [原始目录样例](out/T12/full/) |
| 会议试验复算 | [验收](grade.py) · [逐轮回放与第二套评分](recheck.py) · [输入可检索性](tc_structure.py) · [阅读与错误分类](tc_diagnostics.py) |
| 修订材料、任务、规则 | [补充试验方案](revision_protocol.md) · [锁定文件](revisions.lock.json) · [原文投影](revision_sources.py) · [题目与标注](revision_tasks.py) |
| 修订试验复算 | [构造](revision_prepare.py) · [运行](revision_run.py) · [验收](revision_score.py) |
| 会议案例与误判分析 | [候选标题](inspect_topics.py) · [首轮与后续检索](tc_steps.py) · [两种口径敏感性](robustness.py) · [去除历史的 T03 对照](t03_probe.py) |
| 企业档案交接 | [复核指南](enterprise/README.md) · [工作区](enterprise/office.py) · [原方案](enterprise/protocol.md) · 附加的一句提醒〔原档〕 |
| 来源与复原 | [公开来源固定版本](sources.json) · [原件清单](tc39_files.json) · [来源检查与缺件复原](restore_sources.py) |

## 离线核验

在项目的第二阶段目录内使用本机 python3，正式检查需要启用断言。主实验核验只依赖标准库、本项目内的原始材料、锁定脚本及客户端审计文件。读取 ContextWeave 压缩包还需要 zstandard。下面的命令只读结果并重建分析表，不会发出任何模型请求。主验收按连续完整批次计算，回放表也列出已完成的额外交接。

~~~zsh
python3 -B restore_sources.py
python3 -B agent.py verify
python3 -B grade.py
python3 -B recheck.py --close
python3 -B tc_structure.py
python3 -B tc_diagnostics.py
python3 -B tc_steps.py
python3 -B inspect_topics.py
python3 -B robustness.py
python3 -B t03_probe.py audit
python3 -B revision_sources.py
python3 -B revision_run.py status
python3 -B revision_score.py
python3 -B revision_recheck.py --close
python3 -B casebook.py
python3 -B offline_verify.py
~~~

会议实验的原始文件来自 [TC39 议程](https://github.com/tc39/agendas/tree/8ff879a9b288fc9a0f4aa1c194b0368a9b50bec8) 与 [逐日纪要](https://github.com/tc39/notes/tree/749ff7411c34689dd86df2f8f31fda74018bb312/meetings)。[提案登记簿](https://github.com/tc39/proposals/tree/442c38c9d02aafadd1e2cb43416c777427adf121) 仅用于抽样。压缩归档不保证含逐日纪要，核验以清单中的独立 Git blob 为准。原件已经保存在本地。如在另一台计算机进行获准的公开数据复原，restore_sources.py 的 --download-missing 选项会按固定提交仅补下缺少的文件，核验大小与 Git blob 标识，已有数据不覆盖。不会恢复原始 GPT 预测。重新运行模型会产生新的随机输出，须单独立项和保留新目录。

## 三类结果如何核查

会议原始文件按 out / 提案编号 / 分支 / 调用序号 存放。request.json 是客户端单条用户消息和输出规格，result.json 是响应及用量，observation.txt 记录检索返回。最后一轮没有检索观察。final.json 记录状态、原回答、检索命令和每次返回的文件行。查看 一个交付的简报〔原档〕 与 [对应队列](out/T12/full/queue.json)。原文中行号从 1 开始，保留空行。查看原件时用 meta/catalog.json 将编号映射到 sources 相对路径。检索结果已出现的文本不一定被模型充分理解，附件不计入自主检索文件数。

修订原始结果按 revision_out / 项目 / 分支 存放。cw_local/ 下的投影和 prompt 只在本地用于非商业研究，不纳入公开分发。原始档案中的文档以每版修改后的非空行计数。文档编号是本实验局部映射，记录时间按对应任务结束时点。审查材料选择见 [限定原文范围](revision_sources.py) 和 [衍生任务说明](revision_protocol.md)。

企业组保留档案、真实返回的记录片段、原始交付、两次盲评和关键词排序。分别统计冲突更新与流程汇总，不混入真实会议样本。按[企业组指南](enterprise/README.md)复算。

[全部生成及评分回执](analysis/verification.json)由[离线核对程序](offline_verify.py)验算。它逐次比对 1,622 次请求与响应，分别核算被试与评分成本，检查四份主要锁定记录、追加调度和供电检查记录。

两份指南的 32 条命令在原机[依序复算](analysis/reproduction_checks.json)均通过。最后通过 `python3 -B verify_report.py` 对照统计输出检查交付与成本表、文件导航和主要报告指纹，记录见[报告表格核对](analysis/report_checks.json)。该核对不会判断自然语言解释的充分性。

## 运行完整性

每次续跑先核对曾发送的请求都有响应，检查独占锁和唯一断点。已完成的交接不再调用。处理中断的检索过程只按原请求、已保存响应和记录的原文重放，新增模型调用从第一个尚未发出的请求开始。任何已发出但没有响应的请求都会阻止后续运行，须先检查技术原因。记录在 dispatch 下。运行保护不改变已锁定的材料、题目、提示、模型、交接方式和评分。客户端验证单条用户输入、空基础指令和空开发者指令、无继承上下文、无外部工具。服务端内部处理并非可审计项。
