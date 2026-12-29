# StateGraph 离线评分口径

[评分器](sg/metrics.py)依据[论文 v1 第 6 节](https://arxiv.org/html/2611.02912v1#S6)和[附录 A.7 式 6–9](https://arxiv.org/html/2611.02912v1#A1.SS7)独立编写。[早期骨架仓库的计分入口](https://github.com/tz6g22/stategraph_project/blob/48fd5b1b6c4a0857ba4211e87d32a8d88efdef2f/scripts/evaluate_all.py)只写占位结果。完整 50 例来自[另一仓库的 v5 快照](https://github.com/tz6g22/naacl_memagent/tree/53f84ad0fac90e1c0644252dd1247d695c220a70/data/benchmarks)，版本与摘要见[设置](settings.json)。尚未用论文逐题预测校验数值，也未验证模型或方法的性能。

## 原题字段核对

仅在独立评测端调用 [`sg.gold.make_gold(rows)`](sg/gold.py)，输入 v5 原始字典列表，输出对应的 `gold`。本函数不读取或保存文件，不生成预测，不对案例做筛选。它可处理子集，完整性的独立检查见[原始批次校验](tests/test_gold.py)。**金标、结构根、拓扑、旧状态和参考边均不可作为模型输入。**

| 核对项目 | v5 批次及本地取值 |
| --- | --- |
| 题目和深度 | 50 例。以 `depth_stratum` 和 `gold_topology.structural_depth` 交叉核对，D0、D1、D2、D3+ 各 10、15、15、10 例。D3+ 的 10 例实际结构深度均为 3 |
| 下游失效 | 显式读取 `gold_propagated_invalidated_states` 的 52 个目标。40 个正深度案例中 29 例有失效目标，11 例目标为空。空目标例依然参与本层计数，误改贡献 FP。不可按实际失效个数重分深度，或将 `gold_propagation` 中的 3 个下游不确定事件计为失效 |
| 状态范围 | 205 个旧状态 ID。以 `gold_direct_invalidated_states`、下游失效、`gold_keep_states`、旧状态不确定、降权五组分区，计 44、52、99、4、6。另有 1 个新状态的不确定标签，不进入旧状态计数。保留项中 10 个原本就属于历史版本 |
| 结构根 | `root_revisions` 与 `gold_topology.root_state_id` 共同确定 50 个根，44 个明确失效、5 个临时覆盖但整体保留、1 个待确认。Impact-F1 排除全部结构根。误伤分母含 5 个应保留根，显式销毁或标记 STALE、NEEDS_RECOMPUTE 仍计误伤。该交叉口径是依据字段和论文作出的本地解读 |
| 边与支持 | `dependency_edges` 共 87 条，77 条 STRICT。其余 10 条 SOFT 与 10 个 `soft_dependency` 标签案例对应，转为 WEAK 供本地边匹配。CVR 取 36 条 STRICT DEPENDS_ON，包括 6 条有支持组标记的边。组标记不会自动视作系统找到了有效独立支持 |

[论文附录 C](https://arxiv.org/html/2611.02912v1#A3)的困难负例数与 v5 逐例字段存在差异。`hard_negative_types` 非空 16 例，合计 17 个标签，包含 6 个临时例外、4 个替代支持、4 个弱依赖、2 个历史和 1 个待定标签。其中一例同时有替代支持和历史标签。按仓库冒烟筛选规则〔原档〕统计从根可达且应保留的下游状态，得到 10 例共 14 个状态。现有字段不足以确认论文的 17 个独立困难负例，保留全部题目。

`gold_behavior.action_consequence` 为真共 36 例，含 28 个普通重规划、4 个带范围重规划、3 个带替代方案重规划和 1 个澄清。另有 23 例含 AFFECTS_ACTION 边，19 例查询类型为 `action_adaptation`。三个概念的分母不能混用。评分器不计算行动决策质量。

## 接口

在本目录使用 `from sg.metrics import score`，执行 `score(gold, predictions)`。一次传一个方法、一个配置的全部重复轮次。两个参数均为非空列表，每行是字典。评分只在作答结束后读取金标。状态对齐使用预先固定的旧状态 ID，所有方法用相同的 ID 集和参考边。由自由文本匹配状态、识别新的断言版本或对齐别名的工作不在此函数内。

| 金标字段 | 内容 |
| --- | --- |
| `case_id`、`depth` | 唯一题号字符串、非负整数深度。3 及以上合并到 D3+ |
| `states` | 所有可评旧状态 ID 列表，包含直接变化的根 |
| `roots`、`direct_roots` | 前者为结构根，后者为其中明确应失效的子集。v5 投影总是提供两者。手写算例若省略后者，默认结构根全部应失效 |
| `targets`、`preserved` | 下游应失效和应保留状态的 ID 列表。前者不含根，后者可含临时覆盖根。两者与直接失效根互斥。D0 的下游目标须为空 |
| `strict_pairs` | 共享的严格 DEPENDS_ON 参考边列表。每项是 `[前提ID, 下游ID]`。弱依赖、DERIVED_FROM 和 AFFECTS_ACTION 不进入 CVR |
| `edges` | 可选。最终依赖边的完整参考集合，用于额外诊断 |

| 预测字段 | 内容 |
| --- | --- |
| `case_id`、`run_id` | 题号、重复轮编号，均为字符串。每个组合必须恰好出现一次 |
| `statuses` | 每个旧状态 ID 对应一个最终状态。允许 CURRENT、STALE、NEEDS_RECOMPUTE、HISTORICAL、UNCERTAIN、DOWNWEIGHT |
| `invalidated` | 系统明确判失效的旧状态 ID 列表，可包含根。下游评分剔除结构根，误伤率另查应保留的根 |
| `alt_support` | 系统判定尚有独立、充分、适用的替代支持的下游状态 ID 列表。不能使用金标代填 |
| `edges` | 可选。系统最终确认的边列表。若提供，零条边用空列表表示 |

两侧的边均用 `[前提ID, 下游ID, 关系, 强度]`。关系取 DEPENDS_ON、DERIVED_FROM 或 AFFECTS_ACTION，强度取 STRICT 或 WEAK。每侧的全部记录应统一提供或统一省略此字段。只要一侧缺少边集，就不计算边诊断。若给出金标边集，共享严格参考边必须在其中。

缺题、重复 ID、状态不全、非法 ID、标签冲突或一轮内缺少部分题目会触发 `ValueError`。本函数只能核查输入中已出现的轮次及金标题目。若整轮记录或整批金标丢失，需另对照预先登记的轮次清单、题号和材料摘要。禁止删去执行失败的题目后改用较小分母。

## 输出与分母

百分数保留计算精度，零分母输出 `None`，序列化为 JSON 的 `null`。缺某一正深度层或该层 F1 无定义时，`all_f1` 也为 `None`。局部数据仍可检查各层分数及计数。

| 键 | 算法 |
| --- | --- |
| `by_depth` | D0、D1、D2、D3+ 分别汇总全部题目与轮次的 TP、FP、FN。精确率、召回率和 F1 从汇总计数计算，F1 的分子为 2TP，分母为 2TP + FP + FN。空预测且有应失效状态时 F1 为 0 |
| `all_f1` | D1、D2、D3+ 的 F1 按各层独立题数加权。论文中为 15、15、10。D0 只作单独诊断。其他规模使用实际题数，仅供本地检查 |
| `over_inv` | 所有轮次、全部深度误判失效的保留状态总数 ÷ 应保留总数。某些 FP 可能不在应保留集合中 |
| `under_inv` | 所有轮次、全部深度漏掉的下游应失效状态总数 ÷ 下游应失效状态总数 |
| `cvr` | 每条共享参考边在前提非 CURRENT 且下游缺独立支持时激活。激活后下游仍为 CURRENT 即违规。跨题、跨轮汇总违规数 ÷ 激活数。不同系统可能激活不同数量的边 |
| `counts`、`detail` | 汇总计数和逐题逐轮的命中、漏改、误改、误伤 ID，以及激活、违规边列表。另有 `cases`、`run_ids`、`observations` 供核对分母 |

## 本地约定和证据边界

- 论文未给出旧状态字段到失效集合的完整代码。这里对非根的 STALE、NEEDS_RECOMPUTE 要求显式记入失效集合，HISTORICAL 仅在记录明确判失效时计入。CURRENT、UNCERTAIN 和 DOWNWEIGHT 不能作为失效。临时范围变化和动作决策应另评。适配器须保留最终状态与显式集合，遇到冲突停止评分。
- `root_noncurrent_proxy` 是明确应失效的根被改成非 CURRENT 的比例。它无法验证新值是否正确，不代表论文的直接更新准确率。将根标为不确定也可能使该代理上升。
- `edge_f1_proxy` 对所有深度和轮次的有向边四元组作完全匹配，再汇总计数计算 F1。论文未公开完整的边匹配细节，故不据此声称复得论文的 Edge F1。边的方向、关系、强度中任一不同均计为不匹配。
- 评分器不判定一条替代证据实际上是否独立。需另核来源和路径，并结合 CVR 的激活分母检查是否存在滥报独立支持的情况。记录中缺少状态分类依据或替代证据时，不应默认补成 CURRENT 或空列表。

在本目录运行以下两项检查。[评分算例](tests/test_metrics.py)和[投影算例](tests/test_gold.py)使用合成数据。对正式 v5 原始行只核对文件摘要、题号、字段关系和批次总数，不产生任何预测或实验分数。

```sh
.venv/bin/python -B -m unittest discover -s tests -p test_metrics.py -v
.venv/bin/python -B -m unittest discover -s tests -p test_gold.py -v
```

## 附注 · 封存预测后的 ID 对齐

[`sg.align.align(row, pred)`](sg/align.py) 是本地对齐诊断，论文未明确规定此匹配方法。只有在各方法预测均已封存、调用方完成封存校验后，独立评测端才可将 v5 原始行与同题的一条预测交给此函数。函数不负责封存、校验摘要、读写文件或向模型传递信息。不得根据对齐失败信息回填或修改已封存预测。

预测除上表所列字段外，还须提供 `observations`，即每个预测旧节点 ID 对应的唯一历史观察 ID。对齐使用 `old_states.evidence_id`，逐一匹配该题预测与参考的旧状态。输出重映射 `statuses`、`invalidated`、`alt_support` 和可选 `edges` 中的节点 ID，保留系统原有的状态、关系和强度，交给 `score` 评分。禁止按列表位置、文本相似度、标签或最有利得分猜测对应关系。

批次结构核对发现，205 个旧状态在各自题内均有唯一历史来源。49 题的历史观察与旧状态一一对应，1 题的 5 条历史观察对应 4 个旧状态。该题额外一条历史观察可以不产生预测状态。若系统为此生成额外旧节点，依然按多余预测处理。程序未对真实预测做过匹配，以上结构检查无法推断真实模型输出的可对齐比例。

一个状态引用多条历史、同一历史支持多个预测节点、文件缺字段、引用替换新状态、预测缺失或多余等，均抛出 `AlignmentError` 并提供 `case_id`、`run_id`、`code` 和错误原因，不返回部分结果。读取 JSON 时需由调用方拒绝重复的字典键，已转成字典的对象无法还原被覆盖的键。出现任何失败须保留失败记录和原分母，报告未对齐数量与原因。不能删除问题样本后把部分结果当作完整 50 例成绩。该检查只核对证据来源和 ID，无法保证节点语义、状态抽取和推理本身正确。

使用 `.venv/bin/python -B -m unittest discover -s tests -p test_align.py -v` 可运行[仅使用合成数据的对齐检查](tests/test_align.py)。
