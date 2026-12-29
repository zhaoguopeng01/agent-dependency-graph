# 开放的六项研究问题

[研究报告](research.md) · [运行准备](reproduce.md) · [贡献与署名](../CONTRIBUTING.md) · [GitHub 议题](https://github.com/zhaoguopeng01/agent-dependency-graph/issues)

**先看[本次复核与勘误](audit.md)。** 五组共同对齐 0 题。已见题只作开发诊断，实验前给出的主观胜算已撤回。新方法或计分变动请保留原始结果、另立版本。

优先解决评价对象和执行中断，确保各方法有共同可比的样本。建边与对照复核可以并行。任务设计宜先测自然材料中是否存在可区分的关系，再开展新实验。这里的验收材料是协作建议，原实验的指标和失败记录不随之改变。

## 1　旧状态如何一一对齐？ / Align old states without answer leakage

[参与 #1](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/1) · [返回预测的 447 个节点](../evidence/predictions.tsv) · [复盘中的 019 语义错配](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/诊断与改进方案_待审.md)

Define what is being scored before choosing a matching rule. Test both ambiguous matches and plausible but wrong ones.

**现有证据**　88 份预测中有 48 份未对齐，其中 43 份同源多节点、5 份来源集合不符。来源唯一也可能把一般规则错配给一次具体行动。SCB_019 的提醒规则和某次旧提醒是两个对象。

**想请你验证**　为历史状态定义稳定、与答案无关的外部标识。覆盖同源多个状态、跨条合并、历史内更正、同值不同用途和确实不可判定的情况。把主来源、对象、属性、时段、用途的一致性分开报告。

**怎样复核贡献**　提供至少一组会被现行来源匹配接受但语义错配的例子和一组应拒绝的歧义例。冻结映射后才能读答案。五组用同一映射，给出覆盖、冲突、错误匹配和拒判数。禁止按最终分数选配、用多数表决代替语义或覆盖原成绩。

[统一计分](../logic/04_方法与代码/G6.0正式评测/judge60.py) · [状态投影](../logic/04_方法与代码/关系网适配/StateChangeBench/common.py) · [87 项复核](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/全文组87个对齐旧项.csv)

```sh
python3 -IB tools/trace.py 9
```

## 2　减少合法更新被中止的情况 / Separate graph validation from edit permissions

[参与 #2](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/2) · [核对 24 次历史中止和 14 次后续中止](../logic/05_实验记录/G60-SCB-FIVE-001/记录.md)

Make malformed or inapplicable edits diagnosable without granting permission to change unrelated history.

**现有证据**　G6.0 在历史写入停止 24 题，更新或核查再停 14 题。SCB_002 重用了历史编号。SCB_006 中节点没有可删旧边，核查意见却进入删边前置检查。

**想请你验证**　由程序分配全局编号，局部引用先做无歧义映射。分别表示核查意见、编辑提案和实际获准执行的变更。定义何时整题中止、何时保留原状并标为未决，禁止静默忽略错误。

**怎样复核贡献**　附可执行的重复编号、未知目标、无绑定核查、被归档节点和错误引证测试。验证历史不可覆写、无权改边时没有副作用、每个失败有可追踪原因。报告运行覆盖与决策正确性，保留现行严格口径。

[写入与求值](../logic/04_方法与代码/G6.0/g60/graph.py) · [复核与仲裁](../logic/04_方法与代码/G6.0/g60/pipeline.py) · [取证记录](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/250题次取证.csv)

```sh
python3 -IB tools/trace.py 6
```

## 3　如何从旧用途恢复缺失的依赖？ / Recover causal prerequisites beyond the first hop

[参与 #3](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/3) · [四项漏改的执行归因](audit.md)

Distinguish evidence that an old statement was true from evidence that its original use still applies.

**现有证据**　25 个可检查的下游目标中，反查新增 6 个来源候选，全部在第一跳。12 份完整预测共 9 项撤销，传播新增 0。019、035 各有两项下游漏改，这四项有前向动作、无反查直接动作，仲裁先转为未决并跳过改边。

**想请你验证**　分别记录旧事实、旧用途成立的必要条件、替代路径与新观察。为候选记录提名、验证、准入、写回、下游重算和最终行动。区分找到了来源、建成了正确的边、改对了结果。

**怎样复核贡献**　提供改期、迁移或等价的独立合成最小例。加入仍在有效时段、另有独立依据、歧义不足以撤销的保留对照。在相同语义输入下单独关闭反查和传播，逐项展示漏改、误伤与未决。接受无收益的结果。

[52 个目标](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/52项下游追踪.csv) · [58 项核查](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/58项旧文核查.csv) · [裁决逻辑](../logic/04_方法与代码/G6.0/g60/pipeline.py)

```sh
python3 -IB tools/trace.py 19
python3 -IB tools/trace.py 35
```

## 4　复核两种论文对照的实际接入 / Audit StateGraph and CUPMem + Cascade adapters

[参与 #4](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/4) · [本地重建的适用范围](../logic/04_方法与代码/G6.0/公平性约定.md)

Identify which differences come from the adapter, validation or projection. Reproduction gaps must remain explicit.

**现有证据**　两种本地重建对照各尝试 50 题。15 份返回结果均未保留边。另 85 份未完成，不能假定其图结构。StateGraph 有 18 题停在修订键检查。CUPMem 有 517 次非空排序，但类型与多来源转换会阻断执行。

**想请你验证**　追踪提取、属性身份、节点转换、修订、关系验证、级联与失效投影。给出支持和反驳当前实现的上游版本依据，区分原有校验与本地新增约束。

**怎样复核贡献**　附明确版本、上游文件定位、最小正反例和逐步差异。至少包含一条正确产生依赖的轨迹与一条无依赖的保留轨迹。分别报告原生输出和投影结果。缺失的论文组件不凭猜测补成官方实现。

[上游核查](../logic/04_方法与代码/G6.0/上游核查.md) · [桥接实现](../logic/04_方法与代码/G6.0/peers/bridge.py) · [对照轨迹](../logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/两种对照100题次.csv)

```sh
python3 -IB tools/trace.py 4
```

## 5　设计能区分联合替代路径的任务 / Test joint support and alternative paths

[参与 #5](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/5) · 请先[安装示例依赖](reproduce.md)。独立任务用于区分机制，当前 50 道已见题缺少该结构的增益证据。

Separate a solver's behavior on a known graph from a model's ability to discover that graph in new documents.

**现有证据**　26 份完成历史建图的样本里，没有一个目标同时由两条多条件路径支持。G 与逐边对照的 245 对请求及解码相同，12 份完整输出相同。仅凭这批样本无法识别路径合并的贡献。

**想请你验证**　构造 (A ∧ B) ∨ (C ∧ D) 与同词汇干扰例。分别测试已知图求值、盲建图与新行动交付。覆盖双路均断、一路幸存、共享根、循环依赖、非穷尽支持和范围变化。

**怎样复核贡献**　提交可公开的生成规则、按来源隔离的划分、独立验收器和失败样例。比较同一历史下的联合路径与逐边、开关反查与等信息无图基线。给出结构出现率、抽取率、判断差异和最终误伤，禁止只抽取有利结果。

[最小示例](../examples/alternatives.py) · [机制测试](../logic/04_方法与代码/G6.0/tests/test_g60.py) · [结构诊断](../logic/05_实验记录/G60-SCB-FIVE-001/diagnostics.json)

```sh
.venv/bin/python -IB examples/alternatives.py
```

## 6　持久图能否提高整单质量或降低全程成本？ / Test end-to-end value against equal-budget controls

[参与 #6](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/6) · [分开核算整单用量与复核回放](audit.md)

Find a public multi-stage project where decisions depend on older evidence. Count all work, including failures.

**现有证据**　一个六期项目中，G 与主动查档各交付 6/6，G 可核词元为对照的 4.53 倍。旧答复回放只把复核输入降低了 7.87%。另一次七项目测试里，扫描同一份读取记录也能避免 19 个漏改。

**想请你验证**　先选至少四个连续时点、有多个成果和用途的公开任务。说明为何当期材料、上期实稿和独立短查仍不足。设计稳定对照、隐含变化、替代支持和可独立验收的错误后果。

**怎样复核贡献**　先提交有来源和使用条件的任务卡、预先确定的验收项、近期检索反证和同预算比较方案。记录持久图、按需扫描及主动查档的建档、维护、补读、复核、返工和最终质量。按项目配对，报告失败和净成本。可以先交不调用模型的设计或证伪结果。

[六期终审](../history/长程任务续作研究/05_动态知识维护/关系网主线/G5_5_实际任务验证_v1/supervision/08_独立终审.md) · [任务准入](../history/长程任务续作研究/05_动态知识维护/关系网主线/G5_5_运行纠偏_v1/03_任务准入与运行说明.md) · [七项目对照](../history/长程任务续作研究/05_动态知识维护/关系网主线/G5_独立局部验证_v1/00_评审.md)

```sh
python3 -IB tools/verify.py
python3 -IBS examples/handoff.py
```

## 跨问题的检查项

- 历史任务的引用解析曾把观测时间当成文件引用。复现时需同时保留正常文件号、日期、表格和无标注旧稿。
- 选择性复核仍送出 138 条稳定行。先检查同一阅读上下文内的重复传输，再评估能否在不漏掉新信息的情况下缩小范围。
- 自动销项、重新打开和跨期语义缓存仅有模拟证据。版本、范围、权限或支持条件改变时，旧意见不能直接复用。
- 对错题的改动属于开发过程。正式结论要有未见材料、独立判读和预先指定的失败处理。逐题证据与反例都欢迎提交。
