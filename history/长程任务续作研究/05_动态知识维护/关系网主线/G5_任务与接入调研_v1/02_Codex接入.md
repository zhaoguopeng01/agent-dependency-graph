# 把 G 接入 Codex 后如何验证独立收益

**可以在开源 Codex 中局部替换历史记忆模块。** 建议先做不改源码的接入核查，再用同一份开源程序的不同运行分支验证记忆替换。首次只改变跨期历史维护和当前证据选择。保留现有模型、推理、工具、文件访问、审批、压缩与安全控制。接入成功和论文级收益分别验收。

本次只做调研和设计。未构建或运行改造版，未改用户端、配置或实验任务，未读取凭据，未启动模型和 benchmark。公开接口按官方 [0.179.0 发布页](https://github.com/openai/codex/releases/tag/rust-v0.179.0)及 [def35dc 完整提交](https://github.com/openai/codex/commit/def35dcf1e9d26e96d542cbe87d9db15d088cb6b)分析。未确认本机版本与之相同。

## 1. 能替换到哪里

| 路径 | 可做的工作 | 可支持的结论 |
|---|---|---|
| 原版 CLI 的 [MCP](https://learn.chatgpt.com/docs/extend/mcp) 与 [Hooks](https://learn.chatgpt.com/docs/hooks) | 用 MCP 暴露查询工具。工具钩子观察部分调用，UserPromptSubmit 可附加开发者上下文。PreModelRequest 和 PostModelRequest 只做诊断，不能改请求内容 | 能验证外接工具的可用性。模型可能不调用工具，工具钩子也无法完整观察任意脚本内部读取 |
| 官方 [app-server](https://learn.chatgpt.com/docs/app-server) 外接本地维护进程 | 通过标准输入输出接收轮次、执行、变更与用量事件。可在下一轮前用 thread/inject_items 追加预先构造的上下文。协议会持久保存这些内容 | 适合先验收收件、恢复和证据提示。追加无法删除前文里的过期信息，不能称已替换对话历史或原生压缩 |
| 开源 CLI / app-server 的隔离源码副本 | 由 Rust 扩展接收事件、切换记忆读写、按当前任务提供证据，复用本地 Python 版 G | 在同一版本上可检验原生记忆替换、增量增强及图本身的贡献。需要另行编译和验证 |
| 用户正在使用的桌面端及云端 | 官方[开源范围](https://learn.chatgpt.com/docs/open-source)确认了 CLI 和 app-server。没有查到桌面端允许热替换内置记忆组件的公开合约 | 不以修改日常使用的 App 或托管服务作为研究前提，结论限于所测开源版本 |

**为何不能简单换一个后端？** 该版的 [MemoriesBackend](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/memories/src/backend.rs) 有列举、读取、搜索和添加便笺等方法。[扩展实现](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/memories/src/extension.rs)在启用专用工具时实例化本地后端，[初始摘要](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/memories/src/prompts.rs)仍从磁盘单独读取。再加上独立的后台写入，仅替换工具检索会留下原摘要和原写入路径。[库导出](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/memories/src/lib.rs)也没有公布任意 Python 后端的运行时热插拔接口。

## 2. 推荐的最小源码改造

1. **控制读写开关。** 在 [app-server/src/extensions.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/app-server/src/extensions.rs) 中控制 `codex_memories_extension::install` 及新研究扩展的注册。在 [turn_processor.rs](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/app-server/src/request_processors/turn_processor.rs) 核对 `start_memories_startup_task` 的触发条件。替换组在独立配置关闭原生记忆功能并验明无原生读写，保留原样组。只关 `memories.use_memories` 不足以停掉写入，`memories.generate_memories` 管的是新会话是否作为输入。[官方记忆设置](https://learn.chatgpt.com/docs/customization/memories)
2. **观测与更新。** 通过 [TurnLifecycleContributor](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/extension-api/src/contributors.rs) 的 `on_item_completed` 追加候选记录。在 `on_turn_stop` 核验实际文件差异、命令状态和版本，完成整轮提交。中止或错误时保留已落盘的变化为待核，禁止把半成品标记成已验证。下轮前再检查外部新增资料和工作区变化，不能假定变化都来自上一轮。
3. **按任务读取。** 首选同一源文件的 `TurnInputContributor::contribute`。其 [TurnInputContext](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/ext/extension-api/src/contributors/turn_input.rs) 持有当前 `user_input`、轮次和环境信息，可以返回上下文片段。只附当前适用内容、来源指针、冲突与失效提示，外部材料始终作为数据。必要时提供同权限的原件查询工具。新窗口及压缩后重建入口可用 `ContextContributor::contribute_thread_context`。按用户轮次调用不会自动覆盖一轮内的所有模型请求，若任务在同一轮不断变化，需要另测工具回执后的更新时间。
4. **保留原生压缩。** [本地压缩](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/compact.rs)与[远端压缩路径](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/compact_remote_v2.rs)有独立实现。若错误仅来自当前对话中仍然可见的旧结论，记忆替换可能没有效果。先计量这类错误，再决定是否单独验证压缩。不能把服务器内部实现当成可替换组件。

建议 G 作为只服务于当前实验项目的常驻本地进程，Rust 通过本地管道传递变化、查询和提交结果。保留 [G5 原版入口](../G5_v1/g5.py)和后续版本的独立标识。不要每个工具调用都启动 Python、恢复全部快照。每个操作至少标明项目、时间点、线程、轮次、事项、当前来源版本、输出摘要和核验状态，以项目和实验组为界隔离，按事项去重，并验证跨轮恢复和失效清除。

### 哪些证据可以入网

* [协议中的命令动作](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/app-server-protocol/src/protocol/v2/item.rs)只做尽力解析。出现文件名、曾经打开或同时提交多个文件，只能记为看过或候选。脚本隐式读取、后台进程和未跟踪文件须另查，无法观察时记录未知。
* 对齐 [G5 接入边界](../G4_rc14_v1/03_继承映射与接入.md)。`record_edit` 保存编辑凭据，`record_result` 的输入组来自真实执行绑定或明确核验。无法确认时不得从标准答案补边。变更后用 `source_changes` 查范围，再核对版本与当前用途。绑定事实需要 `claims` 和独立核准。`state_of.current` 不能证明原文或计算结果正确。
* 旧稿中 29 次编辑全部能登记但显式日程原件引用为零。仅接入工具事件可能复现这一缺口。用[旧档局部验证](../G5_独立局部验证_v1/00_评审.md)中的编号提示、输入错绑、撤项和不变项先做回放。让日志组也获得同样的对象号、字段和检查结果。

## 3. 为什么可以跑 benchmark，如何避免失真

[Harbor 的自定义智能体接口](https://docs.harborframework.com/agents/custom-agents)允许用 `BaseInstalledAgent` 在任务环境内运行自定义 CLI，也允许以 `BaseAgent` 从外部控制环境。建议使用同一适配器，只切换后端，保留原题、可见资料、时限和外部验收器。不得把凭据放入题目或提交目录。若评测要求独立题目，不允许相互继承，就不能拼接无关题目制造记忆优势。人为增加分期、改任务或增加提示的结果必须另列为衍生评估。

**最合适的是具有自然交接、同项目依赖演化与独立验收的连续任务。** 单次单轮解决孤立问题时，上一轮的历史不能发挥作用。此类题可测额外开销和误伤，不宜成为主证据。先分开报告同线程连续工作、同项目新线程接班两种情况。

建议在固定同一模型、推理档、压缩、权限、工具、预算、项目输入与验收的条件下，用以下配对检验回答不同问题。

| 对照 | 要回答的问题 |
|---|---|
| A 原版开源 Codex，记录原始设置和实际触发 | 与现行系统相比能带来多少净提升 |
| B 同一构建只关闭原生长期记忆，仍保留会话和工作区 | 任务对额外的跨期记忆是否敏感 |
| C 关闭原生长期记忆，接入字段级执行日志、逐层复核和内容不变停传 | 同样的信息及核验，仅用简单方法能做到什么程度 |
| D 关闭原生长期记忆，由 G 负责 | D 对 C 是图机制的主要归因检验，D 对 A 是整体替换效果 |
| E 原生记忆与 G 并用，按需补测 | 额外能力是否互补，不能算作替换结果 |

若 A 默认没有启用记忆，保留原样结果，同时增加**确认原生记忆已实际工作**的对照。原生[后台写入](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/memories/write/src/start.rs)会跳过临时线程、非根智能体等情况，还受可用数据库和额度影响。官方说明也指出记忆生成会等待会话空闲。区分真实即时交接与原生后台已完成再交接两种条件，分别计等待和资源消耗。若无合格会话或无法确认记忆被读取，标记未暴露，不声称战胜成熟原生记忆。用单独的测试环境隔离每个项目及实验组，不读取个人历史。

## 4. 分步验收与停止条件

1. **离线接入核对。** 在独立副本检查版本和生成的协议 schema。先验证重复回执不重复入账、中断后不误放行、外部文件变更可见、错误内容正确绑定版本仍能被标为待核、无关变化不误伤。实测计算和查询耗时。未形成可追溯依赖先解决采集问题。
2. **接口等价核对。** 将改造版切回原版分支，与未改造的同标签程序比较固定输入下的可见上下文、工具清单、实际读写和预算。用无模型的协议回放先检查新旧分支。若接入本身改变其他能力，先排除混杂。外接方案若使用 `thread/inject_items`，验证实际送达、过期提示、恢复后重复和压缩后重载。不得依赖该调用撤回旧历史。
3. **获得交付实验授权后才小批运行。** 同项目按组独立继承，记录各组看到的同源外部更新和自身产生的不同历史。只用截至该期的信息。主指标为最终可用结果与净误伤，另报应改未改、错误沿用、错误中间结果造成的新错、未授权使用、复核量及成本。按项目成对统计，不把字段、回合当成独立样本。若 C 与 D 同样正确且 D 更贵，不能把对 B 的改善归给持久关系网。

[官方认证文档](https://learn.chatgpt.com/docs/auth)区分 ChatGPT 订阅与 API 计费。[app-server 文档](https://learn.chatgpt.com/docs/app-server#auth-endpoints)说明本地认证场景及使用界限。保留官方认证流程，改造版能否访问目标模型、使用订阅和维持相同路由均需实测。不把订阅当通用 API，不为实验自动切至收费接口。用 `model/list`、`model/rerouted`、`thread/tokenUsage/updated` 和额度信息核对实际档位与消耗。对重试、缓存、后台记忆模型、验证、索引、持久化、等待、存储分别计量，未观察到的费用标为未知。若无法确认同一模型，拆开报告，不能做配对优劣结论。
