# 独立验收前置要求 · Codex 0.179.0 的记忆对照

此页是执行前判据。只读核查了已封存的源码、补丁、运行器和记录，未实施新实验。源码行号均相对 v2 源码包〔原档〕 中的 `codex-rs/`。包内含 v2 研究补丁。核实原版时应对照 v2 补丁〔原档〕 和 [上游文件摘要](../../G5_1_Codex源码接入_v2/originals.json)，另核 v3 差异〔原档〕。不把研究构建当作官方发行程序。

## 1. 先确认实际对照

- 选独立的官方发行副本或同提交未改构建作为校准项。比较研究构建关闭 G 的 A 与校准项的首请求、原生记忆使用和非记忆工具。主试验用同一研究构建，A 开原生记忆，D 开 G。若缺少未改构建或官方副本，仅可说明研究版两个分支的差异。原先临时编译根已清理，不能凭历史日志宣称本次已经运行。
- 两组从相同许可、历史档案和工作区的独立副本开始。不得只给 D 人工写好的依赖、解法或预先筛选的目标文件。若本批局部机制必须使用这些，登记为结构化接入诊断。原生档案与 G 的输入来源一致，后台写入、检索、额外读盘、重试、恢复和调用均记成本。保留 A、D，官方校准与失败注入不作为额外成绩组。
- v3 的 [trial.py 第 52–80 行](../../G5_1_Codex真实采纳_v3/trial.py) 白名单只留两种业务工具，会遮蔽原生摘要和检索工具。禁止经此重组后再认定 A 有记忆。验收处须是最终接收的模型请求，保存原生、G、任务、普通工具各自的来源和摘要。检查非记忆指令、工具参数、权限、执行结果的规范化差异。预先固定随机路径、计时、调用编号等豁免项。

## 2. 隔离实程序和响应服务

复用 [pilot.py 第 10–74 行](../../G5_1_Codex接入_v1/pilot.py) 的 `app-server --listen stdio://` 和 SSE 骨架、隔离策略〔原档〕 及 [provider 配置](../../G5_1_Codex源码接入_v2/experiment_r1.py) 的回环部分。先完成隔离检查再装入无害材料。只用本机白名单端口、随机路径、`requires_openai_auth=false`、`supports_websockets=false`、零自动重试的离线 fixture。拒绝带 Authorization 的请求和未登记路径。禁止用户配置、原有会话、系统钥匙串、真实项目目录、外部 API。临时 HOME、CODEX_HOME、工作区和沙箱每组独立，续会话时只复用该组临时根。仅允许固定无害工具调用，不接受任意命令。观察器和响应服务也应使用隔离路径，不把新票据、原始头、整包输入写入公开日志。

按 `initialize`（声明 experimentalApi）、`initialized`、`thread/start`、`turn/start`、`turn/completed` 推进。监听器按线程、轮次、调用、请求种类分别保留待消费事件，支持并发到达和异步通知。不能按全局请求序号推断路由。每步用 Responses 的 `response.created`、`response.output_item.done`、`response.completed` 返回固定无害动作。未知工具、来源或路由立即停该例。模拟模型只证明程序传输和状态切换，不证明模型理解、采纳或真实费用。

## 3. A 初始摘要和按需查读

两组输入配置相同。D 的原生关闭必须由补丁负责。使用显式版本，先验证 v1，v2 另用全新临时根。以下仅为离线研究配置片段。

```toml
[features]
memories = true

[memories]
version = "v1"
use_memories = true
generate_memories = true
dedicated_tools = true
dual_write = false
min_rollout_idle_hours = 1
```

- 读取专项可用 `ephemeral=true`，避免后台生成干扰。在 `memories/`、`memories_v2/` 分放不同无害标志，摘要首行为 `v1`。核查 `thread/memory/read` 的 `{"threadId":"…"}` 返回值及最终模型首请求。A 只有选中版，D 原生摘要为 null 且模型首请求含当前 G 依据，无需先执行工具。选中版缺失时不应暗用另一版本。见 `app-server/tests/suite/v2/memory_read.rs:51–140`、`ext/memories/src/extension.rs:46–105,139–160`。直接 RPC 读的是文件全文，实际送模摘要另有截断，按关键事实核验。
- 专用工具必须真实执行，不能只数工具名。另备一个未写入摘要的 `rollout_summaries/probe.md`，放入普通查询词和仅正文存在的随机值。按请求公布的真实工具结构发出命名空间 `memories` 的 `list`、`search`、`read`。示例参数分别为 `{"path":"rollout_summaries"}`、`{"queries":["probe-topic"],"context_lines":0}`、`{"path":"rollout_summaries/probe.md","line_offset":2,"max_lines":1}`。令随机值在第二行且不出现在查询中。验证下一份请求出现与调用匹配的真实工具输出、行范围及随机值，前面请求无该值。D 用自己的相应查读机制完成同源定位。目录越界、未授权版本、链接替换须拒绝。见 `ext/memories/src/lib.rs:18–22` 和 `tools/{list,search,read}.rs`。仅测试查读，无需调用写便笺工具。

## 4. 原生后台生成须另验

1. 新隔离根先创建一份无害持久旧线程，保证有真实对话、可解析 rollout、可用状态库。可先关闭 memories 特性并保留 generate_memories=true，避开首次空跑的合并冷却。核实该线程 `memory_mode=enabled`，没有归档，来源属于 CLI、VSCode、atlas、chatgpt。历史时间若需模拟，仅在已关闭程序的专用夹具副本中建立两小时前的合格时间，保留原件及调整清单，标明“模拟空闲期”。不要手工填入提取结果、合并结果或作业成功状态。原生 TOML 将 idle 限在 1–48 小时，源码测试直接构造的 0 不适用于配置文件。依据为 `core/src/config/mod.rs:1786–1799`、`config/src/types.rs:456–459`、`rollout/src/lib.rs:97–104`、`state/src/runtime/memories.rs:153–282`。
2. 开启上述配置，由另一持久根线程真正开始有输入的轮次。必须是新开始的 turn，单发 thread/start 或向正在进行的轮次追加输入不会触发。环境选择项要完成配置，空集合虽可通过 all 判定，为使合并子进程能写入，应使用实验根内的本地环境。当前线程被排除。临时线程、特性关闭、非根来源、状态库不可用会跳过。见 `app-server/src/request_processors/turn_processor.rs:867–879`、`core/src/codex_thread.rs:179–187`、`memories/write/src/start.rs:20–100`。用全新夹具避开工作区锁、作业租期、失败重试及全局合并成功后 6 小时冷却，见 `state/src/runtime/memories.rs:23–26,1168–1183`。
3. 两阶段均可能带 `turn_trigger=memory_consolidation`。先按 `x-codex-turn-metadata` 的 `request_kind=memory` 和响应 JSON schema 识别提取，核实含合格历史线程的无害事实，排除其他线程标志。只从收到的事实产生固定返回，v1 返回 rollout_summary、rollout_slug、raw_memory，v2 只返回前两项，均为非空字符串。合并由独立内部线程执行，核实独立线程、工具和工作区，可在夹具显式指定相异的提取、合并模型名帮助路由。见 `memories/write/src/startup_tests.rs:734–750,1163–1173`、`phase1_output.rs:61–82`、`runtime.rs:410–445`。
4. 通过该合并线程实际公布的工具读取阶段产物并仅向本组记忆根写入摘要。不可让响应服务自行代写再上报端到端成功。v1 需要 MEMORY.md 和 memory_summary.md。v2 摘要也以 v1 开头，长度小于 10000 字节，依次使用 `## User Profile`、`## User preferences`、`## General Tips`、`## What's in Memory` 标题。核验新产物和工作区基线，见 `memories/write/src/workspace.rs:76–129`、`phase2.rs:120–185,310–376,429–445`。若只收到提取或合并请求，判为部分通过。
5. 前台完成并不意味着后台结束。等待版本对应的 jobs 中 memory_stage1、memory_consolidate_global 成功，选定线程的 stage1_outputs.selected_for_phase2 为 1。关闭重启后，第三个新根首次请求应携带可追溯至旧线程的独有事实。D 不得产生原生提取和合并请求，另验 G 从等量原始材料独立维护并冷启动恢复。缺乏对应能力就单列未通过。

## 5. 其他必须分开的判据

|项目|操作与通过条件|
|---|---|
|同轮切换|有业务工具结果和无工具首请求各验。先有效、后失效、再恢复，核查每次送模的 G 版本唯一且落在对应线程和范围。原始用户、工具历史和原文引用保持可见。更新失败时不得沿用无效断言。|
|压缩|真实发出 `thread/compact/start`，核对空响应之后的 item/started、item/completed 为匹配的 contextCompaction，再核对 turn/completed。压缩前更新一次，压缩后再次更新，继续同线程时核查旧标记来源和有效版本。区分历史摘要中的旧引用与当前有效声明。仅手动本地压缩通过，不外推自动或远端压缩。见 `app-server/tests/suite/v2/compaction.rs:471–615`。|
|冷恢复|正常关闭、重启隔离进程，重置观察器运行内存，`thread/resume` 使用历史 threadId，另开新 turn。再测新线程首请求。两者都核对依据和授权，不允许依靠内存残留或旧工具锚点。|
|子智能体|按真实工具列表调用。若专测 V2，明确启用 multi_agent_v2 和需要的 multi_agent_v2_dynamic_tools。用 collaboration.spawn_agent 分测 fork_turns=none 与 all，分别记录父、子首请求和工具回执。限制子任务范围，核实必要依据可达、无越权材料或串线。内部记忆合并线程不可当业务子智能体，也不得引起递归生成。见 `core/tests/suite/subagent_dynamic_tools.rs:39–112`、`features/src/lib.rs:1875–1908`。|
|隔离与故障|就在实验材料内分置无害标志，覆盖错误版本、其他线程、未发布、评测答案和模拟宿主区。检查模型请求、工具输出、持久记录、重启结果和日志，无越界标志。观察端超时、换号、坏数据、并发、伪造 G 前缀不得使历史文本升为控制指令。D 禁原生工具不能替代普通文件权限隔离。|

各项分别记录程序摘要、原始材料摘要、请求事件链、被检查标志、通过或缺口。不能用历史结果、只读源码推断或模拟服务返回代替本批实程序取证。若只验证同轮功能，结论限定为受控输入路径启用 G 的系统效应。
