# StateGraph · StateChangeBench v5 本地复现环境

依据 D010〔原档〕 准备主实验 RQ3 的无模型环境，结果见 [SG-ENV-001](../../../05_实验记录/SG-ENV-001/记录.md)。本目录没有实验模型配置、供应商请求入口或任何自动发送功能。运行入口只检查本机文件和离线样例。上游副本含不同研究阶段的配置，不作为启动入口。

## 快速复核

在本目录下用 macOS zsh 运行。项目 Python 与系统环境相互隔离。每个命令都可以独立运行。

```zsh
.venv/bin/python -IB verify_sources.py
.venv/bin/python -IB offline.py inputs
.venv/bin/python -IB offline.py check
.venv/bin/python -IB offline.py tests
.venv/bin/python -IB offline.py appendix
.venv/bin/python -IB offline.py diagnose
```

- [版本校验](verify_sources.py)检查四个公开仓库的来源、提交、工作区及冻结的 163 份 G 副本。它输出当前本地代码摘要，与[本次留存](../../../05_实验记录/SG-ENV-001/原始记录/integrity.json)比对即可检查后续变化。
- [离线入口](offline.py)使用隔离模式并禁用字节码写入，清理继承的供应商配置，拦截 Python 网络连接和外部进程启动。该防误用措施不构成操作系统级安全隔离。
- `inputs` 在单独进程读取纯题面〔原档〕，校验摘要、字段与顺序，封禁该入口读取原始标注、答案和划分信息。检查全部历史写入载荷和每题首个提取请求，停在收到任何模型响应之前。输出只含摘要和数量。
- `prepare` 是独立的数据准备命令。由冻结分支 v5 原件生成[题库清单](../../../03_题库与标注/划分清单/StateChangeBench-v5.json)，已有文件必须逐字节匹配。题面严格复用冻结版 statechangebench_runtime_case〔原档〕，只含题号、历史、更新和查询。参考图、状态、答案与解释保留在独立评测侧。
- `check` 核查依赖、源文件、数据及[固定语义响应的链路](sg/v3check.py)，并检查论文 A.6 回答条数与字符上限、附录 D.1 已披露示例。它会读标注以检查完整性，禁止用作作答进程。
- `tests` 运行本地合成测试和原件结构检查。`snapshot-tests` 运行公开快照自带测试。`staged-tests` 在临时副本给上游测试提供冻结分支的 scripts 路径，两者都保留失败退出码。旧骨架的 `early-tests` 单独执行。三套上游测试均不表示论文任务得分。

## 版本及重建

- 标注采用 [tz6g22/naacl_memagent 冻结分支 53f84ad](https://github.com/tz6g22/naacl_memagent/tree/53f84ad0fac90e1c0644252dd1247d695c220a70)。原始文件〔原档〕与[论文附录 D.1](https://arxiv.org/html/2611.02912v1#A4.SS1)的 SHA-256 完全一致。该分支的正式评测配置仍指向外部 v4，另有早期模型选项。仅复用适用的数据、公开函数、测试依赖与元数据。
- 运行源码选用 [xiaoqi-7/naacl 0308907](https://github.com/xiaoqi-7/naacl/tree/0308907a4b208b05a652bb25ba09e26eeba71dee/stategraph/state)。九个 V3 文件及 canonical_state.py 与[另一个主分支 d052cac](https://github.com/tz6g22/naacl_memagent/tree/d052cac83ec3c36dd11de87f3e3f604fcd83c83d/stategraph/state)相同。发布日期相近、文件相同均不能确认论文最终运行提交。早期 [48fd5b1](https://github.com/tz6g22/stategraph_project/tree/48fd5b1b6c4a0857ba4211e87d32a8d88efdef2f) 保留备查，只有五例开发样本，方向和实现都与后期有差异。
- [设置](settings.json)记录仓库版本和论文报告的参数，不读取 API 凭证。冻结仓库主环境记录为 Linux Python 3.12.3。本地用 macOS arm64 Python 3.12.2，非同机镜像。依赖根据可用平台和导入要求选取并锁定。独立重建使用 `/bin/zsh rebuild.zsh 新环境目录`，从本地 .cache/wheels 按 [54 个依赖摘要](requirements.lock) 安装并自动复核。只接受尚不存在的目录。可用 PYTHON312 指向同平台的 3.12。重建依赖于此项目内保留的仓库副本、题库和缓存。

## 论文原件与本地实现的界限

1. 公开源码未找到附录 D 的 streaming_v3.py。[离线串联层](sg/replay.py)提供单次变化任务的逐步请求与响应回放。逐条提取历史状态，更新前发现和验证旧依赖，直接修订后考察有新节点的候选对，检查替代支持，执行级联、门控与重算。每次响应都要匹配请求摘要和结构。历史推理阶段不泄露更新或查询。论文没有公开的调度、补充语义判断、跨步版本合并和证据排序规则均未假定已经复原。输入过长时明确报错，不自定截断策略。这里不连接实验模型。
2. [合成回放](tests/test_replay.py)只用编造的容量变化及固定响应测试流程。[附录 D.1 回放](cascade.md)已知三个依赖、变动根和独立支持条件，不能用来验证自然语言建图、自动判断依赖或行动成功率。弱依赖的降权传播和替代支持筛选存在代码与论文表述的差异，保留快照原行为。
3. [评测口径](metrics.md)列出分母和假设。[封存与验收](sg/batch.py)先由 seal 固定一个方法、配置、题面摘要和预登记的全部轮次。将返回的回执哈希独立记入实验记录。全部方法封存后才能由独立进程 evaluate 复核、对齐和评分。缺失或不唯一匹配须保留错误明细，不允许静默减少分母。回执只检测内容变化，不证明提交者身份。
4. 论文主指标按结构深度分组，40 例正深度中有 11 例没有下游失效目标。评测端保留这些题以计算误改。当前未取得论文逐次预测、完整匹配脚本和重复次数，无法宣称数值复现。未启动 G5.5 对比或其他补充基准。
