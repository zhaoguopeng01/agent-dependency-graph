# 智能体的依赖关系网 G · Agent Dependency Graph

一次改期之后，旧场地的预订和旧时间的提醒还有效吗？一份旧文件可以准确记录曾经发生的事，却已不足以支持下一步行动。这里研究智能体怎样留下依据、识别变化、找回受影响的工作，并保留仍然有效的部分。

[复核与勘误](docs/audit.md) · [研究报告](docs/research.md) · [版本与实验索引](docs/archive.md) · [复算和运行](docs/reproduce.md) · [待解决问题](docs/questions.md) · [参与和署名](CONTRIBUTING.md) · [English](docs/english.md)

> **2026-12-30 复核**　五组没有共同可计分题。早期胜算估计已撤回。019 与 035 的四项漏改均在仲裁时先转为未决，未执行后续改边。首版两份早期资料的匿名键冲突已修复。[查看复算证据与适用范围](docs/audit.md) · [报告数据问题](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/new?template=correction.md)

**正在寻找合作者。** 欢迎在 [Issues](https://github.com/zhaoguopeng01/agent-dependency-graph/issues) 提交反例、独立复核、方法设计或可复现的实现。对论文研究及发表有实质帮助、符合投稿要求并愿意参与论文审阅和承担相应责任的贡献者，可以共同署名。具体安排由作者团队和贡献者根据实际贡献协商。

## 证据支持到哪一步

| 研究任务 | 已经观察到的结果 | 仍然缺少的证据 |
|---|---|---|
| [G5.5 连续交付](history/长程任务续作研究/05_动态知识维护/关系网主线/G5_5_实际任务验证_v1/supervision/08_独立终审.md) | 同一项目六期，G 与主动查档各交付 6/6。G 可核词元是对照的 4.53 倍 | 跨项目的净收益、等复核投入下持久图的独立作用 |
| [G5.5 前置筛查](history/长程任务续作研究/05_动态知识维护/关系网主线/G5_5_运行纠偏_v1/00_两项纠偏与验收.md) | 固定历史答复，复核输入从 672,974 降至 620,003，减少 7.87% | 新答复下的交付质量与全程成本 |
| [G6.0 状态更新](logic/05_实验记录/G60-SCB-FIVE-001/记录.md) | 5 组 × 50 道已见题。162 次中止，88 份预测中 40 份严格对齐，覆盖 29 道不同题。五组共同对齐 0 题 | **无法据此给出全卷得分或方法排名** |
| [G6.0 机制诊断](logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/取证说明.md) | 12 份完整输出的 9 个撤销都来自直接判断。26 张更新前历史图中，区分 G 与逐边对照的联合替代路径出现 0 次 | 自然语言建边、反查和传播是否能独立改善结果 |

G5.5 六期交付先于 host-r1 回放。G6.0 独立研究状态更新。两条研究线均未建立相对强对照的综合优势。所有失败、未对齐和已见题均按原分母说明。研究记录截至 2026-12-25，公开整理于 2026-12-30。

## 从一个漏改案例开始

在仓库根目录运行，Python 3.12 标准库即可。以下命令不会联网、读取凭据或调用模型。

```sh
python3 -IB tools/verify.py
python3 -IB tools/trace.py 19
python3 -IBS examples/handoff.py
```

看 [019 的结构记录](logic/05_实验记录/G60-SCB-FIVE-001/ledgers/SCB_019-g60.jsonl)。旧图登记了“预订 → 提醒”，漏掉“上课时间 → 预订”。反查提名此前漏掉的依赖，未给直接动作。仲裁将预订和提醒列为未决，两项均跳过改边。可以从 [裁决逻辑](logic/04_方法与代码/G6.0/g60/pipeline.py) 或 [52 项追踪表](logic/06_证据与结论/分析与复核/G60-SCB-FIVE-001-归因复核/52项下游追踪.csv) 开始。另有 [可运行的双路径反例](examples/alternatives.py)，依赖安装见[复算指南](docs/reproduce.md)。

## 选择协作问题

| 你想检验什么 | 参与入口 |
|---|---|
| 先得到可比较的结果 | [#1 旧状态一一对齐](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/1) · [#2 减少执行中止](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/2) |
| 解释当前失败 | [#3 从旧用途补回依赖](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/3) · [#4 核查两个对照](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/4) |
| 用独立任务检验收益 | [#5 联合替代路径](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/5) · [#6 整单质量和全程成本](https://github.com/zhaoguopeng01/agent-dependency-graph/issues/6) |

已有问题可直接在对应议题中留言。发现数字、链接或结论不符时，请附版本、文件位置、预期与实际读数。无需提供个人联系方式。

## 文件导航

- [长程任务主线](history/长程任务续作研究/05_动态知识维护) 保留先导依据、A–F 实验、G0 至 G5.5，以及相互独立的论文实验线与客户端接入线。
- [状态更新分支](logic) 保留 G5.5 迁移、G6.0 的核心实现、对照适配、单组及五组评测和逐项复核。
- [公开研究文件清单](evidence/inventory.tsv) 每行给出相对路径、公开形式、字节数和 SHA-256。[公开边界](docs/reproduce.md#公开边界) 区分原件、处理后的副本及事件记录。原版目录里的校验值仅用于辨认历史版本。
- 旧文档中的“当前”“待审”和操作说明以记录当日为准。请从本页的离线入口开始。旧实验环境与实际付费入口不属于复算依赖。

## Research collaboration

We study when a change makes earlier work unsafe to reuse. The archive includes negative results, structured traces, paired controls and runnable examples. We have **no valid five-way ranking**. Earlier subjective odds were withdrawn. See the [audit and replication notes](docs/english.md#verification). We welcome replications, falsification tests and proposals in English or Chinese. Substantial research contributions can lead to co-authorship under the [contribution policy](CONTRIBUTING.md). [Read the English brief](docs/english.md) or [pick an issue](https://github.com/zhaoguopeng01/agent-dependency-graph/issues).
