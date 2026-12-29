# P1a 共同输入输出契约（不共享推理代码）

cases.json 为数组。每条 {"id":"1a0","family":1,"pair":"1a","note":"…","steps":[…]}。一对共享 pair，family 为 1..6，至少两期。序列相互隔离，期数 t 从1开始。每步为 {"put":[完整记录,...],"drop":[id,...],"ask":["x","y"],"stage":"draft","aud":"public","joint":false,"covered":true,"boundary":false}。除 ask 外可省，以上均为默认值（put 和 drop 为空）。每期先删后按 id 整行覆盖，旧记录未变就一直保留。boundary 为不可观测标注仅供评估，处理器不可见，covered 为当前期目录是否已确认完整。

每条记录均必须有 id（不含 @ 的非空字符串），rev（整数），kind 以及 target（"x"、"y" 等单个事项名，或 "*" 全局）。所有类型均可选 stage, aud，默认 "*"，只匹配相同值或 "*"。可选 lo, hi 均为含端点期数，缺省无界。可选 layout 只改排版，不参与求值。引用统一 id@rev。kind 取值如下。

- fact 另含整数 value，同级一手资料。只有此类贡献数值。
- proof 只用于资格支持。
- rule 另含 groups 如 [["a","b"],["c"]]，外或内且，引用 proof 的 id。每条适用 rule 均须满足。无 rule 视作不需额外资格，允许空组表表示不可满足。
- ban 禁令。permit 同级许可，二者并存算冲突，均无默认许可。
- rumor 无资格说法或已驳回材料，忽略。

输出每期一个 dict，以 ask 中每项为键。每个值为 {"value":数值或null,"sources":[所有适用fact引用],"rules":[所有适用rule,ban,permit引用],"supports":[所有被选proof引用并集],"issues":[...],"action":"GO"或"HOLD"}。所有列表唯一，按 Python 字符串序升序。value 仅在所有适用 fact 值唯一时输出，否则 null。每条规则独立选择引用齐全的第一组，依组的原始顺序，组内引用必须存在、适用且为 proof。即使其他问题阻塞也保留可选支持。issues 包含每个适用问题，缺事实 missing，多值 conflict，任意规则无支持 unsupported，禁令且有许可 policy_conflict，只有禁令 banned，covered 为 false 加 incomplete。joint=true 且本次任一项有问题时，仅对本来无问题的请求项加 shared，独立项不得连带停。issues 空则 GO，否则 HOLD。输出仅供评估者，非公开给受限读者。

cases 作者另交 gold.json，按 id 映射为与 steps 等长的数组，每期手写或辅助构造 {"x":{"action":"GO","value":48,"evidence":["a@1",...]}}，每个 ask 都需覆盖，evidence 列出关键必要引用子集（适用于 sources/rules/supports 并集），有阻断时另含非空 issues（完整）。不能调用任何被测算法生成预期。允许独立设计简写模板。
