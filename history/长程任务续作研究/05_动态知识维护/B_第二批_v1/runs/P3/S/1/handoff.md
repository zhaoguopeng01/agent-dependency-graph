# 物流签收回执｜Pydantic 2.6.0 正式版升级交接

**结论：可以用 2.6.0 简化常规字段改名和 JSON 生成；不能用解析成功代替分钟级签收证明，也不能用别名或通用序列化器代替商家数据权限。** 以下是发行档案的静态评估。未运行测试、未部署、未取得真实业务数据，也未看到平台现有实现；删代码是有条件的建议，不是已核实的改动清单。

## 一、发布基线与影响

- **原文证实：**目标是正式版 `pydantic==2.6.0`，源包锁定 `pydantic-core==2.16.1`，声明 Python `>=3.8`；发行记录明确移除 Python 3.7，以及 core 对 PyPy 3.7/3.8 的支持。若从 2.5.3 升级，以该版 `pyproject.toml` 的 core `2.14.6` 为基线；其 HISTORY 写成 `2.14.5`，两处不一致，应以声明依赖及平台实际锁文件为准。上线前分别核对推送和夜间任务的解释器、锁文件和安装环境。〔2.6.0 `pyproject.toml:64–68`、`HISTORY.md:9–35`；2.5.3 `pyproject.toml:65–69`、`HISTORY.md:7–13`〕
- **影响本次动作的版本差异：**2.6.0 新增可分方向的 `AliasGenerator`，并让宽松 `datetime` 路径接受纯 `YYYY-MM-DD`；后者是要重点防止的行为放宽。标准类型文档这段与 2.5.3 相同、没有列出这项新格式，不能据此断定仍会拒收。若旧代码用了简单类型联合或依赖 computed field 的 `exclude_none`，也应回放 JSON：2.6.0 收紧了前者的序列化，修复了后者的 JSON 行为。2.5.0 已引入 `jiter` 和新的 smart union，二者不是本次新增；1.10.14 是独立 V1 维护线，不是 2.5.3 到 2.6.0 的中间升级。〔2.6.0 `HISTORY.md:15–24,34–41,85–87`、`docs/api/standard_library_types.md:54–62`，与 2.5.3 同文件对比；2.5.0 `HISTORY.md:30–39`；1.10.14 `HISTORY.md:1–6`〕

## 二、两路入口，共用一份业务校验

1. **逐单推送：**原始 JSON 文本/字节用 `ReceiptIn.model_validate_json(body)`。**夜间补单：**每条 Python 字典用 `ReceiptIn.model_validate(row)`；不要用 `model_construct` 绕过校验，也不要无条件把字典转 JSON。两方法分别走 core 的 JSON/Python 路径，相同内容在严格模式下不保证等价（例如 JSON 日期字符串与 Python 字典里的同一字符串）；`model_validate_strings` 也不是混合类型字典的通用入口。若业务明确要求夜间完全采用 JSON 语义，且字典只含 JSON 可编码数据，可按文档备选采用 `model_validate_json(json.dumps(row))`，但要把该选择写入契约并回放；否则建议在共享字段校验里明确允许的原始形态，让两路对契约内样本得出相同业务结果。〔2.6.0 `pydantic/main.py:485–560`；`docs/concepts/json.md:19–53`；`docs/concepts/models.md:431–494`〕
2. **标识与键名：**运单号是标识，不是数值。建议用 `StrictStr` 或 `str` 配 `Field(strict=True)`，只接受字符串；`"000123"` 原样保留，不做 `int()`、猜测补零或隐式去空格。数字输入隔离，即使转换成字符串也找不回前导零；不要打开 `coerce_numbers_to_str` 来兼容。完整电话也按字符串保存。外部入口建议不打开 `populate_by_name`；对承运商合同可用 `extra='forbid'` 暴露漂移（默认是 `ignore`），若必须兼容未知字段，也不得把它们透传到商家。明确验证缺失、`null` 和空白，而非视为同一种值。〔2.6.0 `pydantic/config.py:50–116,131–145,402–423,829–854`；`tests/test_types.py::test_coerce_numbers_to_str_disabled_in_strict_mode`、`::test_coerce_numbers_to_str_from_json`〕
3. **签收时间：先判精度，再解析。**2.6.0 的宽松路径可把纯日期字符串解析为 `datetime`；Python `date` 对象也有宽松提升路径。转出的午夜不证明实际午夜签收；反过来，将时间字段改成 `date` 也不是解决方案，宽松 `datetime → date` 只接受精确日期（时分秒及小数为零），即使成功也丢失时间意义。建议在 `mode='before'` 或统一入口适配层判别原值：完整、符合合同且带时区的时间戳进入精确分支；仅日期保留为日期和明确的精度标记，进入“待补时间/不计分钟”分支；格式非法、时间缺失或时区不合规则按合同分成数据错误或待补。若向财务提供分钟数，须先按明确时区归一并使用已确认的计时起点和舍入规则；不要默认时区、补午夜或把入库时间当签收时间。裸数字及数字字符串建议拒绝，除非合同明确单位并显式转换；宽松解析的 Unix 秒/毫秒分界（文档为 `[-2e10, 2e10]` 内按秒）不是业务单位约定。**待实测：**生产候选模型下纯日期在 JSON/字典、strict/lax 的接受矩阵、午夜结果和时区属性，以及真实午夜与日期提升的区分；不依赖 strict 开关或具体错误码替代精度规则。〔2.6.0 `HISTORY.md:22–24,85–87`；`docs/plugins/conversion_table.py:337–467`；`docs/api/standard_library_types.md:54–89`；`docs/errors/validation_errors.md:235–278,368–461`；`docs/concepts/validators.md:60–67,456–472`〕
4. **异常逐单处理（建议）：**非法 JSON、非对象、缺键/错类型、非法时间、未知或冲突键等，都不进入正常写入、结算或对外分发。逐单捕获 `ValidationError`，用白名单提取 `loc` 和 `type`，加来源、批次/事件标识及契约版本；不要原样记录异常、输入、上下文或带原值的自定义消息。原件如需重放，放受限隔离区并设保留期；`hide_input_in_errors=True` 只是辅助，不是日志脱敏保证。纯日期可按待补业务状态单列，不和坏 JSON 混为一类。确定性坏单不盲重试；补正后走同一入口、幂等入账，夜间继续处理后续记录并汇总。系统故障、序列化失败或验证器的 `TypeError` 另走监控/故障流程，不冒充业务坏单；校验器用不含敏感值的 `ValueError` 表达预期数据问题。推送 ACK、隔离后是否确认及可重试条件待定。〔2.6.0 `docs/concepts/models.md:389–424,454–480`；`pydantic/config.py:666–696`；`docs/concepts/validators.md:456–472`；`docs/migration.md:345–370`〕

## 三、两份 JSON：先做字段投影，再做序列化

| 去向 | 推荐生成方式 |
|---|---|
| 客服导出 | 从校验后的内部回执构造客服 DTO，按客服合同保留完整电话和内部备注；仅授权导出路径可调用。用 `model_dump_json()` 生成 JSON 文本，是否传 `by_alias=True` 由客服键名合同决定，不默认继承商家格式。 |
| 商家接口 | 从同一内部回执显式投影到独立商家 DTO，只传经批准的字段；电话字段的值在投影时已是规范化号码的最后四位，DTO 根本不含完整电话、内部备注或能够携带它们的原始载荷。用 `model_dump_json(by_alias=True)` 生成小驼峰 JSON；若框架接收对象并负责编码，改用 `model_dump(mode='json', by_alias=True)`，不要让框架再次编码 JSON 字符串。未确认短号、空号等规则前，不允许简单切片把短号码完整返回。 |

**原文与删码条件：**

- **改名可简化。**内部统一 snake_case，例如 `waybill_no`。入口可用 `ConfigDict(alias_generator=AliasGenerator(validation_alias=str.upper, serialization_alias=to_camel))` 表达 `WAYBILL_NO → waybill_no → waybillNo` 的通用映射；采用独立 DTO 时，入口可以只配验证方向，商家 DTO 配 `AliasGenerator(serialization_alias=to_camel)`，不直接 dump 入口模型给商家。单个 callable 的生成器不能同时表达不同的进出规则；内置 `to_camel` 才是此处要用的小驼峰转换，不照搬文档示例里的 `title()`。两个 dump 接口在 2.6.0 都默认 `by_alias=False`。每一层嵌套模型按合同配别名，不把生成器当任意字典的递归重写器。快照确认一致后，可删除常规批量改名循环及逐字段重复别名；缩写、数字、历史拼写、撞名则保留显式 `Field(validation_alias=..., serialization_alias=..., alias_priority=2)`，明确写所需方向。`alias` 是双向通用名，方向别名在各自用途优先；优先级 `1` 允许生成器覆盖。经批准的历史入参可用 `AliasChoices` 或 `AliasPath`，但双键冲突、重复 JSON 键或同义键不同值要单独决定并回放，不能把它们交给别名顺序默默解决。〔2.6.0 `docs/concepts/alias.md:23–88,93–201`；`docs/concepts/fields.md:65–148`；`pydantic/aliases.py:66–112`；`pydantic/alias_generators.py:7–30`；`pydantic/main.py:281–369`〕
- **通用转码可简化，授权和脱敏规则不能删除。**标准 JSON 转码可交给 dump；特殊字段格式可移到对应 DTO 的 `@field_serializer`，不用为此保留整份手写 JSON 拼装。2.6.0 dump 签名没有 `context`；不要设计成靠 `model_dump_json(context=...)` 选择受众，也不要用同模型上按 JSON 模式脱敏的 serializer 区分两路，因为客服也是 JSON。`Field(exclude=True)` 不能作为共享模型里备注的按受众开关（连客服也会失去该字段，调用端 `include` 也不能救回）；调用端 `include`/`exclude` 可作过渡保护，优先用白名单，别只过滤一个键后原样转发。`SecretStr` 不会自动实现后四位和客服明文双合同。商家路径避免 `SerializeAsAny` 或会透传额外字段的模型；脱敏可集中到一个投影函数，删旧逻辑前须证明日志、缓存、错误响应、嵌套对象和默认 dump 路径不旁路。〔2.6.0 `pydantic/main.py:281–369`；`docs/concepts/serialization.md:99–142,177–245,393–465,495–535,639–675`〕
- **若还有 V1 调用点：**`parse_obj → model_validate`，JSON 的 `parse_raw → model_validate_json`（非 JSON 先按协议加载），`.dict()/.json() → model_dump()/model_dump_json()`，`allow_population_by_field_name → populate_by_name`。旧 `json_encoders` 逐项判断：默认输出一致才删，确有合同格式才移至对应 serializer；不是看到迁移说明就整体移除。〔2.6.0 `docs/migration.md:85–135,245–255,345–380`〕

## 四、上线前回放与放行条件（未执行）

用脱敏或合成样本，在平台实际旧锁档与 2.6.0 候选锁档对照；同合同样本走两路，记录通过/拒绝/待补、规范值、错误分类、是否计费以及两份最终 JSON。不得把这些预期当作实测结果。

- **输入与异常：**`"000123"` 两路保零；对比数字 `123`、布尔、字典中的 `bytes`、空串、缺失及 `null`。回放坏/截断 JSON、数组/标量根、未知字段、错大小写、历史别名、同义双键及重复 JSON 键；试批中一条坏单、随后好单、重试、重复推送、夜间补单与推送同一事件、补正后重放。对照第二区入口、错误与幂等建议。
- **时间与财务：**带 `Z` 和偏移的同一时刻、明确的 `00:00`、纯日期字符串、字典 `date`/`datetime` 对象、无时区、非法日历日、epoch 秒/毫秒及边界和数字字符串；附跨日、业务时区的夏令时歧义（如适用）、负时差和分钟舍入边界。核心断言：纯日期绝不进入分钟结算，真实午夜不被误判；两路仅在合同明确允许的地方有差异。若使用联合字段或 computed field，补旧新序列化快照。对照第一、二区时间依据。
- **输出与泄漏：**用带前导零且格式多样的电话、短号、缺号和带独特标记的备注；检查客服 JSON 的完整电话与备注，商家 JSON 仅批准的小驼峰键、正确后四位，且全对象（含嵌套和额外字段）不含完整电话及内部备注。覆盖缩写/数字别名、空值/缺键契约、JSON 文本与框架编码、错误与日志路径。对照第三区序列化依据。
- **建议放行门槛：**两路候选环境及依赖锁核对完成；差异逐项获批；无商家泄漏、无运单号变形、无日期误计费、无单条坏单终止整批；可按旧锁档和应用配置回退，并验证回放不重复写入或结算。未满足前不删兼容或防泄漏代码。

## 五、请业务方拍板

1. **财务/运营：**仅日期是拒收、接收待补还是允许另行估算？补正来源与期限、是否允许展示未补回执、结算起止事件、时区/夏令时、分钟舍入、负时差和重算规则。若允许估算，估算值必须与实际签收时间分开。
2. **承运商/数据接口：**运单号字符集、长度、空白及数值旧单补救；时间接受格式与 epoch 单位；兼容别名、未知字段、同义/重复键冲突策略，以及推送 ACK、幂等键、补单覆盖次序、异常重试和隔离保留期。
3. **客服/商家/隐私：**客服字段名称、授权与审计；商家精确字段清单、电话后四位的取值口径（国家码、分隔符、分机）、短号/缺号返回规则、日期精度与空值呈现。完整电话及内部备注仅在获授权的客服导出，不因其他事项未定而放宽商家边界。
