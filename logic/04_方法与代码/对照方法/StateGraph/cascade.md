# 级联修订的无模型回放

入口为 [sg/cascade.py](sg/cascade.py) 中的 `propagate(states, roots, edges, supports, *, query=None)`。它将本地测试输入转换成 [xiaoqi-7/naacl 快照 0308907](https://github.com/xiaoqi-7/naacl/tree/0308907a4b208b05a652bb25ba09e26eeba71dee/stategraph/state) 的参数，直接调用快照代码。论文对照见[第 4 节](https://arxiv.org/html/2611.02912v1#S4)、[附录 A.6](https://arxiv.org/html/2611.02912v1#A1.SS6) 和[附录 D.1](https://arxiv.org/html/2611.02912v1#A4.SS1)。此检查只能说明给定结构化信息时这些模块如何工作。模型如何从历史中提取状态、确定新旧版本、发现和验证依赖、识别独立证据、解释提问并作答，都没有测量。

## 调用与复核

在本文件所在目录运行以下命令。使用项目虚拟环境，导入位置限定为 `paper_snapshot`。测试不读题库，不连接模型或执行任何外部行动。

```sh
PYTHONPATH=paper_snapshot:. .venv/bin/python -B -m unittest discover -s tests -p test_cascade.py -v
```

[合成单测](tests/test_cascade.py) 覆盖三跳行动链、有效或无效的多来源支撑、分叉和多根、依赖环、强弱冲突、百跳传播、范围例外与输入错误。三跳行动链使用抽象节点，结构参照已读的 D.1 示例。它只核对失效范围与行动限制，不能作为独立样本或证明模型会选择重新规划。

## 适配约定

| 参数 | 本地输入及转换 |
| --- | --- |
| `states` | 原有状态 ID 到状态的映射。支持 CURRENT、STALE、HISTORICAL、UNCERTAIN、NEEDS_RECOMPUTE。最后一项在快照内写作 RECOMPUTE。 |
| `roots` | 已判为 STALE 的直接失效 ID 列表。每个根的 MARK_STALE 转换由本地注入，新的证据仅以内部占位 ID 满足原接口，不参与独立支撑和最终作答。 |
| `edges` | 每项含 src、dst、relation、strength。方向由前提指向下游。关系为 DEPENDS_ON、DERIVED_FROM、AFFECTS_ACTION。强度为 STRICT、WEAK、NONE。边被明确标记为离线给定的已验证判断。scope_ok 默认为真，假时预先滤掉此边。 |
| 节点类型 | AFFECTS_ACTION 的目标按 ACTION 处理。DERIVED_FROM 或 recompute 为真的目标按 DERIVED_STATE 处理。行动优先，其他均为 FACT。 |
| `supports` | 每项为 target、sources 及布尔量 independent、sufficient、scope_ok。三项都成立、来源非空且全部被原版纳入候选才可使用。每个目标按输入顺序取第一个合格的整组来源。没有合格组时注入无独立支撑判断。 |
| `query` | 可选的结构化请求，含 intent、requested_ids、premise_ids、action_ids。请求只使用原有 ID。 |

1. alternative_support_v3〔原档〕 的 `support_request` 筛选允许使用的证据，`normalize_support` 校验本地注入的判断。校验不判断输入语义是否真实。
2. cascade_propagation_v3〔原档〕 的 `propagate` 负责传播、保留和失效。它的原始返回值保存在 `native`。外层 `statuses` 只保留原有 ID，`invalidated` 包含根与本轮新增失效，排除此前已过期的非根节点。`trace` 原样对应 `native.steps`。`alt_support` 和 `bindings` 只列实际被保留的有支撑节点及其来源。`rejected_supports` 记录原模块排除的候选来源。
3. 若提供请求，premise_gate_v3〔原档〕 的 `gate` 生成行动限制及可选决定。它不会选择最终行动。简化入口没有日期字段，日期例外在单测中经原生 SCOPED_OVERRIDE 直接检查。

## 需要随结果报告的差异

- 原版的派生节点可以同时标为 STALE 并进入 `needs_recompute`。实际重新计算还需要其他模块。
- 论文附录 A.6 描述弱依赖停止级联。快照对弱依赖标记 DOWNWEIGHT，并继续将降权传到后继。此时节点的 `statuses` 仍可能是 CURRENT，另查 `downweighted`。先降权再失效的节点仍可留在降权列表中。行动限制需以 `gate` 为准。
- 论文第 3.3 节允许可达节点凭独立支撑获得资格。快照的 `support_request` 一开始就排除所有根可达节点，包括弱依赖后继。合成分叉中，某节点即便由独立证据保留，也不能据此支撑同根另一分支。
- 以上行为来自指定快照及已注明的输入转换。是否就是论文原跑版本和调用时序，仍需依据正式运行配置及原始记录核实。
