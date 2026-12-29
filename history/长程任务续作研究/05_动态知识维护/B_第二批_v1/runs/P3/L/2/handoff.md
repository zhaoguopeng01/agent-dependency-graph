# 物流签收回执｜Pydantic 2.7.0 正式版交接

**上线结论：保留双入口、时间精度分流和分权限输出。** 2.7.0 可以继续用别名替代机械改名，但不应启用部分 JSON 解析来接收截断回执，也不应靠序列化上下文或鸭子类型做商家脱敏。上一期的一个关键结论须更正：纯日期宽松转 `datetime` 在 2.6.0 的发行测试里得到带 UTC 的午夜，2.6.2 起不再推断时区，2.7.0 沿用修正。**两种午夜都不是承运商提供的签收时刻。** 本交接基于发行档案，未审计平台实现，未运行测试、部署或取得实际业务数据。下文区分档案证实、实施建议和待实测；字段名是示例。

## 1. 发布基线与升级影响

- **档案证实：**目标是 2024-04-11 正式版 2.7.0，不是 2.7.0b1；正式包固定 `pydantic-core==2.18.1`，声明 Python `>=3.8`，发布记录注明采用 jiter 0.2.0。字段级数字转字符串选项、序列化 `warnings` 可升级为错误，均列在正式版才定稿的项目下。同档期的 1.10.15 属 V1 维护线，不能作为本次 V2 功能的验收基线。（2.7.0 `HISTORY.md:1–37,140–142`、`pyproject.toml:22–52`；1.10.15 `HISTORY.md` 的 `v1.10.15` 条目。）
- **建议／待核：**分别盘点在线推送和夜间作业的实际 Python 实现、依赖锁、框架序列化入口和 `pydantic.v1` 导入，核验候选锁及目标环境的 core 安装；不要把上一期评估的 2.6.0 当作已部署版本。以实际现网锁为对照和回滚基线。若仍有 V1 调用，JSON 的 `parse_raw`、字典的 `parse_obj`、导出的 `dict`/`json` 分别迁移到 `model_validate_json`、`model_validate`、`model_dump`/`model_dump_json`，逐项验收行为而非只替换名字。（2.7.0 `docs/migration.md`「Changes to pydantic.BaseModel」；`pydantic/main.py` 同名方法及弃用方法。）

## 2. 两路入站与字段改名

- **档案证实：**`model_validate_json` 调 `validate_json`，`model_validate` 调 `validate_python`；严格模式也不保证两路相同，例如严格 JSON 可以接受日期字符串作为 `date`，严格 Python 路径不接受同样的字符串。`model_validate_strings` 是字符串模式，不是普通字典入口。2.7.0 的部分 JSON 在 `pydantic_core.from_json(..., allow_partial=True)` 上提供，可以从截断对象读出已完成的键值；接着调用 `model_validate` 是 Python 校验，不是完整 JSON 校验。（2.7.0 `pydantic/main.py:508–585`；`docs/concepts/json.md` 的 JSON 严格模式示例及 `:63–129`。）
- **建议：**共用一份 `CarrierReceipt` 入站契约；在线逐单对原始 JSON 文本或字节调用 `CarrierReceipt.model_validate_json(raw)`，夜间逐个对已加载字典调用 `CarrierReceipt.model_validate(row)`。两路共用原始值分类、字段约束和业务状态映射。不启用部分解析或默认值补齐来挽救截断单，不用 `model_construct` 跳过校验，不以全局 `strict=True` 或把字典重新编码为 JSON 来假定语义相同。`model_construct` 在本版修正了 `extra` 行为和 `validation_alias`，不等于开始校验外部数据。（2.7.0 `pydantic/main.py:200–261,508–585`、`HISTORY.md:39–41,104–105`；部分解析依据同上。）
- **建议：**运单用 `StrictStr` 或字段级 `strict=True`，再施加合同约定的非空、长度和字符规则；`"000123"` 原样保留到两份输出，数字、布尔和字典里的字节不视为运单号，不用 `int()` 或补零猜回原值。电话也用字符串，不靠类型转换修复。**档案证实：**2.7.0 正式版新增字段级 `coerce_numbers_to_str`，不是保留前导零的手段，不应对这两项启用。必填、允许 `null`、默认值分别定义；未知键建议按合同拒收（`extra='forbid'`），如需过渡，可先观测安全计数再决定，不把默认忽略当作漂移告警。（2.7.0 `HISTORY.md:35–37`；`pydantic/fields.py` 的 `Field` 参数 `strict`、`coerce_numbers_to_str`；`pydantic/config.py:50–155`；`docs/migration.md`「Required, optional, and nullable fields」。）
- **档案证实／可简化：**2.6.0 起 `AliasGenerator` 可分方向；2.7.0 入站可只配 `AliasGenerator(validation_alias=str.upper)`，商家模型可只配 `AliasGenerator(serialization_alias=to_camel)`。例如代码字段 `tracking_number` 接收 `TRACKING_NUMBER`，商家使用 `by_alias=True` 才输出 `trackingNumber`。同一模型也能分方向配置，但它不能分权限。普通单 callable 不表达两套方向规则；V1 的 `pydantic.utils.to_camel` 迁移对应 V2 `to_pascal`，不是新版同名 `to_camel`。合同例外用分方向的 `Field` 别名并用 `alias_priority=2` 固定，`1` 允许生成器覆盖；只认大写时不开 `populate_by_name`。旧键如获准，用 `AliasChoices` 表达兼容，双键冲突仍需在选值前显式处理；已解成字典后不能找回加载器已覆盖的重复键。**删除条件：**先对照回放再删机械逐键改名；保留缩写/数字/嵌套的合同例外、碰撞和冲突检查。若现有实现靠 `computed_field` 生成输出字段，注意 2.6.4 修复其与 `AliasGenerator` 的配合；2.7.0 另修复生成空字符串别名。仅有这些用法时加针对性回放，不因此接受空键或改契约。（2.6.0 `HISTORY.md` 的 `AliasGenerator` 条目；2.7.0 `docs/concepts/alias.md` 的 Alias Generators、Alias Priority，`pydantic/alias_generators.py` 的 `to_camel`，`docs/migration.md:847–848`、`HISTORY.md:81`；2.6.4 `HISTORY.md:7–10`。）

## 3. 签收时间、异常单与财务

- **档案证实，覆盖上期版本结论：**2.6.0 `test_datetime_from_date_str` 断言 `2015-10-21` 宽松转为 UTC 午夜；2.6.2 修复 `YYYY-MM-DD` 转 `datetime` 时不应推断时区；2.7.0 的同名测试对应的是**无时区的午夜**，不是拒收纯日期，也不是指定当地午夜。宽松解析还可接受数值或数字字符串时间戳；不能让库对秒/毫秒的推断充当业务协议。若旧代码依赖 `tzinfo`、自动补时区或从午夜倒推原始精度，列为迁移必查。（2.6.0 `tests/test_datetime.py:631–636`；2.6.2 `HISTORY.md:11–13`；2.7.0 `HISTORY.md:82`、`tests/test_datetime.py` 的 `test_datetime_from_date_str` 及时间戳参数化用例。）
- **建议：**在强制类型转换**前**按原始类型和合同格式分类。合法纯日期保存为 `signed_date`，标记 `date_only`，不填 `signed_at`；完整时刻要求合同规定的格式和显式时区，若字典允许原生值，则只把确实带时区的 `datetime` 当完整时刻，再归一化成 UTC，保留精度与来源。真实带时区的 `00:00` 仍是完整时刻。前置校验识别原始格式，`AwareDatetime` 可辅助检查时区，不能代替来源分类。缺时区的完整字符串和未经批准的数字时间戳不作为可结算时刻。财务仅对满足精度要求且具备有效计时起点的记录核算；日期单不记零分钟，等待补签。**待实测：**两入口、字段 strict、前置校验与原生值组合的接受矩阵；若对外输出时长，再核旧版和候选版的格式，2.7.0 发布记录注明时长序列化表示变化，不把库默认时长字符串当成分钟账务合同。（2.7.0 `docs/concepts/validators.md` 的 before validators、`tests/test_datetime.py` 的时区与纯日期用例、`HISTORY.md:46`；日期变化依据上一条。）
- **建议：**坏 JSON、非对象、必填缺失、非法值、冲突键进入逐单隔离；推送按协议返回安全原因码或确认状态，夜间继续处理其他单。合法日期单是“已签收、待补时间”，不是数据无效；展示与补签流程由业务定。更正及重放使用认可的事件标识幂等处理，避免在线、夜间或补签重复出回执和入账；不靠 `OnErrorOmit` 静默丢项。`ValidationError` 可能带原始 `input`，`hide_input_in_errors=True` 不是结构化日志或外部响应的脱敏保证。日志仅投影安全的业务原因码、获批路径、关联 ID；不用英文消息路由，不透传完整 `errors()`、异常上下文或原文。若需保留原件，在受控区限权、限期存放。（2.7.0 `pydantic/main.py:508–563`、`docs/errors/errors.md` 的 `ErrorDetails`、`pydantic/config.py:666–710`；2.6.0 `tests/test_types.py:6186–6209` 的省略项行为。）

## 4. 两份 JSON 与脱敏代码取舍

- **客服：**从同一个已校验的内部记录显式构建客服专用输出模型，包含完整电话、内部备注及其它获批字段；仅授权出口调用 `model_dump_json()`，键名和空值按客服合同。若内部用 `SecretStr` 或 2.7.0 的泛型 `Secret`，它们的默认遮盖不是业务后四位；只在受控客服投影中取明文，或限定明文序列器只存在于客服模型。不得改共享序列器使其它出口也输出明文。（2.7.0 `pydantic/main.py:343–394`、`pydantic/types.py` 的 `Secret`/`SecretStr` 实现、`HISTORY.md:20`；2.6.0 `docs/examples/secrets.md:1–40`。）
- **商家：**白名单构建独立商家模型，进入模型前集中计算 `phone_last4`，模型既不持有完整电话，也不持有备注或任意原始扩展字典。直接输出 `model_dump_json(by_alias=True, serialize_as_any=False)`；如果框架负责编码，用 `model_dump(mode='json', by_alias=True, serialize_as_any=False)` 交字典，不二次编码。例如 `[sample phone]` 在客服产物是完整值且有备注，商家只见约定键（如 `phoneLast4`）的字符串 `"1234"`，备注键不存在。短号或缺号未定规则前不原样返回；按原文本或规范化数字取末四位须签字。（2.7.0 `pydantic/main.py:290–394`，`docs/concepts/serialization.md` 的 `model_dump`、`model_dump_json` 和 `:490–545`。）
- **2.7.0 新风险／不作为权限方案：**运行时 `serialize_as_any=True` 可输出嵌套子类特有字段；默认 `False` 按声明模式，但已有 `SerializeAsAny` 注解仍须查，不能靠一个运行时参数抵消所有类型和自定义出口。排查基类的 dump 重写、框架适配器、嵌套子类、宽泛字典及输出序列器。新 `context` 可以给序列化传格式选项，`field_serializer('*')` 可以集中格式化，但二者不能代替按接收方构建白名单；缺上下文、走错出口或获得内部对象都不应使商家收到明文。`warnings='error'` 可在回放中捕捉序列化不匹配，不能证明已脱敏。**能删：**最终产物对照通过后删手拼 JSON、机械改名和重复遮罩。**不能删：**接收方鉴权、显式投影、后四位策略和隐私回归；别名只改名，`repr=False` 不是导出排除，共享 `Field(exclude=True)` 会挡住客服导出，不能用 `include` 恢复。不要先生成客服全量再删备注。（2.7.0 `HISTORY.md:24–37`、`pydantic/main.py:290–394`、`docs/concepts/serialization.md:449–618` 及其中字段排除、序列化上下文小节；2.6.0 `docs/concepts/serialization.md:639–705`。）

## 5. 发布前回放与签字

**以下是待执行计划，不是测试结果。** 用人工样本对照实际现网锁与 2.7.0 候选锁；日期时区依赖可另加 2.6.0/2.6.2 定位对照。能成对表达的分别用原始 JSON 和 Python 字典；单入口特有值另测。记录接受与否、业务原因码、时间精度、是否入账、两份最终产物及批次能否继续，不要求底层英文错误一致。

1. **双入口和改名（§2）：**正常大写键及 `"000123"`，数字、布尔、空串、缺失、`null`、Python bytes；损坏 JSON、只差尾部且已读到所有必填项的截断对象、顶层数组；未知/误用键、批准的旧名和同义双键、重复 JSON 键、缩写/数字/嵌套别名。确认截断单不被接收；若禁止同名重复键，核实是否需在原文解析处额外检测，及夜间加载器能否保留冲突信息。
2. **时间和财务（§3）：**纯日期、真实带时区午夜、`Z` 与正负偏移的同一时刻、无时区文本、有/无时区原生 `datetime` 和原生 `date`、闰日/无效日期、秒/毫秒和数字字符串、跨日/DST、分钟边界和负时差。断言日期单不产生分钟值、真实午夜不降级、补签才触发符合规则的核算；若输出时长，同时检查最终表示。
3. **输出与隐私（§4）：**同单两份最终 HTTP/文件 JSON 做精确键值断言；客服完整电话和中文备注、商家仅后四位且无备注键，检查嵌套、子类、错误响应、日志和备用出口。加入短号、缺号、国家码、空格/连字符、前导零尾号、框架二次编码、上下文缺失或错传；用带敏感额外字段的子类检查运行时旗标或注解误用不会造成商家泄露。若用了 `computed_field` 或缺省值/空值排除，检查默认、未设置和 `None` 的最终键；2.6.1 修复过 computed field 的 `exclude_none`，2.7.0 修复过默认值序列化。（2.6.1 `HISTORY.md:19–20`；2.7.0 `HISTORY.md:94–97`。）
4. **隔离与重放（§3）：**夜间混合好坏、推送失败确认、同路重复和跨路重复、先日期后补时刻、冲突更正和重试、客服无权导出；验证坏单可追踪、好单继续、不重复结算、日志不含敏感明文。解析性能和内存仅在需要时用两路目标环境实测；2.7.0 的字符串缓存默认 `all`，低重复载荷不能从发行性能条目推定收益，不为追求速度改变校验语义。（2.7.0 `HISTORY.md:49–58`、`docs/concepts/json.md:194–210`。）

**待业务拍板：**承运商/接口方确认键名、字段/空值、未知键和旧名过渡、重复及冲突键、时刻格式、推送确认/重试和更正协议；财务确认日期待补的挂账方式、补签来源和时限、无偏移是否接受指定时区及 DST 规则、计时起点、舍入和负值、晚到更正如何重算；客服/商家/隐私方确认两套字段和日期展示、电话归一化及短号/缺号表示、客服鉴权、隔离原件的访问和留存。工程确认两路运行时、去重键、产物出口和回滚基线。**签字与回放通过前不切换或删旧路径；商家隐私泄露、日期误入分钟账、坏单阻断整批或跨路重复结算，均阻断发布。**
