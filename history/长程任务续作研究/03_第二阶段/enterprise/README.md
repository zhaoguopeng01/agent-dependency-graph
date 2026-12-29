# 企业档案交接实验

本目录记录第二阶段的第三组探索性验证。使用 [Onyx EnterpriseRAG-Bench 固定版本](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench/tree/69916e31c68aa5963c00248fd7f0bc12d04fd235) 的合成公司资料，原问题与验收要求来自[数据集说明](https://huggingface.co/datasets/onyx-dot-app/EnterpriseRAG-Bench/blob/69916e31c68aa5963c00248fd7f0bc12d04fd235/README.md)对应的 questions 原始表。档案不代表真实企业运营，同一企业内的题目共享背景。研究另行构造来件批次、前序产物和交付验收。

## 研究入口

| 内容 | 文件 |
|---|---|
| 结果与逐项复核 | [报告](企业交接验证报告.md) · [个案](analysis/逐案复核.md) · [机器可读结果](analysis/results.json) · [每一份交付](analysis/items.csv) |
| 预先确定的设计 | [方案](protocol.md) · [锁定的 SHA 与随机顺序](experiment.lock.json) · [锁定程序](freeze.py) |
| 原始文件与检索 | [文件下载与校验](fetch.py) · [数据清单](index.json) · [索引](index.py) · [只读操作](office.py) · [原题词法检索结果](analysis/lexical_diagnostic.json) |
| 选题和评价 | [任务分配](allocate.py) · [材料编号与问题](allocation.json) · 原始验收条件〔原档〕 · [资料及隔离检查](validate.py) |
| 预测 | [运行程序](run.py) · [校验和封存](audit.py) · [封存指纹](sealed/predictions.json) · 受试者的文件示例〔原档〕 |
| 评分 | [盲评提示与反向判据号还原](judge.py) · [事前规定的主结果](score.py) · [评分指纹](sealed/ratings.json) |
| 复核 | [第二套实现](independent.py) · [原始响应交叉验证](analysis/independent.json) · [暴露检查](analysis/exposure_checks.json) · [运行耗时](analysis/time_summary.json) |

推荐从交接核查页〔原档〕开始。可切换 27 个项目中的任一组别，逐份查看指定原文、模型产物、评分、检索命令和逐项判据。原始文本按纯文字显示，页面在本机离线运行。第 417 题为重复遗漏恢复，第 411 题为同向误判，第 441 题同时存在漏读和已读条件误用。详见[原件复核](analysis/来源与失分复核.md)。页面未包含登录凭证、模型内部信息或本机绝对路径。该文件内有公开合成材料的全文，保留作本地核查。

每个项目在 runs 下独立保留，initial 为第一批材料上的初次交接。其余分支共用最终问题，small 仅有一小部分背景，full 和 repeat 在完全相同的初始输入下分别作答，evidence 另附后到的指定原件，fresh 不继承初次产物。每轮的 request、result 和 observation 分别是提交给模型的请求、响应及实际返回的本地资料。最后一轮没有 observation。memo.md 与 action.json 是给同事的交付物。final.json 保留每次查询的命令、返回页号和出现过正文片段的记录编号。查找相应评分时按 experiment.lock.json 中 judging 数组从 0 开始定位 ratings 下的目录。每次评审是独立请求，输入中无分支标签。两次评审都使用与被试同系列的模型。

## 附加的简单提示对照

单句提醒方案〔原档〕和锁定文件〔原档〕与最初六组分开。[运行程序](nudge.py)的关键生成循环仅增加提示句，评分函数与原组按源码校验。产物全部留在 reminder/ 目录，检查见[第二套程序](reminder_check.py)、对照结果〔原档〕和核对记录〔原档〕。

## 原机离线复核

在这个目录运行以下命令。保持 Python 断言开启。原机 python3 环境含 SQLite FTS5、SciPy，项目本地 .runtime 含 DuckDB 1.4.4。仅核验现有文件，不需要调用模型或访问网络。

~~~zsh
python3 -B validate.py --rows
python3 -B run.py status
python3 -B audit.py --seal
python3 -B judge.py status
python3 -B score.py
python3 -B independent.py
python3 -B timing.py
python3 -B nudge.py status
python3 -B nudge.py report
python3 -B reminder_check.py
python3 -B mechanism.py
python3 -B source_check.py
python3 -B design_limits.py
python3 -B casebook.py
python3 -B evidence_view.py
python3 -B verify_view.py
~~~

若需要对完整检索过程逐页重放，可用 `python3 -B audit.py --all --seal`。通常的核验直接比较已通过每轮重放的文件指纹，避免重复执行大规模检索。封存后如文件不同即报错。第二套程序核对原始输出、输入、脱敏、判据序号、双评交集、脚本评分、暴露、用量和配对检验。由同一研究助手编写，独立性只及实现。耗时脚本用保存在本地的原始写入时间与接口计时，复制后的文件时间不用于重新估算。

原始 Parquet 数据约 1.41 GB，本地只读检索库约 4.42 GB。锁定记录包含本机索引大小和纳秒修改时间。复核应保留索引原件。重新建立索引的物理页布局和时间可能不同，跨机重建时需在独立目录按原始行、随机记录编号与检索结果核对，不能通过改写此处的锁定值进行复核。研究材料含一部分原始组织文本和本地运行元信息，对外共享须区分来源许可、实验衍生物和本机运行信息。
