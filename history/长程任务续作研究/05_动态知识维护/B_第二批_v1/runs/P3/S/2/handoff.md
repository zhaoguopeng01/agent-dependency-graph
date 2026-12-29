# 物流签收回执｜Pydantic 2.7.0 正式版升级交接

**结论：两路入口保留各自的验证 API，共用业务规则；纯日期不参与分钟结算；客服和商家继续用独立输出模型。** 2.7.0 可以接管常规改名和 JSON 转码，也新增了序列化上下文，但不应把受众权限交给 dump 参数。本交接是发行档案静态评估：未运行测试、未部署、未取得实际业务数据，也未审阅平台现有实现。下文区分档案证实的库行为、建议和待回放的结果。

## 一、版本基线与本轮变化

- **目标锁档：**正式版 `pydantic==2.7.0`，源包声明 `pydantic-core==2.18.1`、Python `>=3.8`，发行记录采用 `jiter` 0.2.0；`jiter` 本身早在 2.5.0 已引入。推送服务和夜间任务各自核对解释器、依赖锁和实际安装环境；比较基线用平台当前锁档，不假定上一份 2.6.0 评估已上线。若旧环境是 2.5.3，该版依赖声明是 core 2.14.6，与其发行记录不一致，以声明和实际锁档为准。1.10.15 是另行维护的 V1，新增 `pydantic.v1` 命名空间，不是本次目标或必经版本。〔2.7.0 `pyproject.toml:47–52`、`HISTORY.md:1–13,425–432`；2.5.3 `pyproject.toml:65–69`、`HISTORY.md:7–13`；1.10.15 `HISTORY.md:1–5`〕
- **时间修正不等于收紧输入：**2.6.0 引入宽松的纯日期字符串到 `datetime`；2.6.2 的修复是这种转换**不应推断时区**，不是重新拒绝纯日期。2.7.0 发行记录同时列出对应的测试修正。不要利用旧版推断出的时区，也不要用新结果是否带时区反推原始精度。若旧环境含 2.6.0/2.6.1，特别回放这项差异。〔2.6.0 `HISTORY.md:22–24,85–87`；2.6.2 `HISTORY.md:7–13`；2.7.0 `HISTORY.md:81–82,180–184`〕
- **别名修正按使用面回放：**方向别名是 2.6.0 功能，不是 2.7.0 新增。2.6.4 修复 `AliasGenerator` 与 `computed_field` 的配合；2.7.0 修复生成器的空字符串别名，以及 `model_construct` 对验证别名的处理。若使用计算字段或此类例外键，纳入快照；`model_construct` 的修复不使它成为外部输入验证入口。若已有嵌套判别联合或自定义 `PlainValidator`，也回放模型建模和对应样本：2.6.1、2.6.3/2.6.4 和 2.7.0 有相关修复。〔2.6.0 `HISTORY.md:15–24`；2.6.1 `HISTORY.md:13–20`；2.6.3 `HISTORY.md:11–13`；2.6.4 `HISTORY.md:7–10`；2.7.0 `HISTORY.md:71–72,81,90–91,102–105`、`pydantic/main.py::BaseModel.model_construct`〕

## 二、入口、签收精度和异常单

1. **两路入口。**承运商每条完整 JSON 文本或字节走 `ReceiptIn.model_validate_json(body)`；夜间每条字典走 `ReceiptIn.model_validate(row)`。两者分别调用 core 的 JSON 与 Python 验证，不保证严格模式语义相同：例如 JSON 没有原生日期类型，严格验证也可接受某些日期字符串，而 Python 字典中的同一字符串可能被拒。建议在共享的原值检查与字段规则中明确允许形态，不把 `model_validate_strings` 当混合类型字典入口，不用 `model_construct`。仅当契约明确要夜间采用 JSON 语义且输入可按该契约编码时，才考虑把字典编码回 JSON；这不是默认兼容手段。2.7.0 的部分 JSON 能力是 `pydantic_core.from_json(..., allow_partial=True)`，不是本版 `model_validate_json` 的选项；逐单签收必须完整，截断体不能靠部分解析加默认值变成正常单。JSON 字符串缓存及解析性能变化不改变此契约，吞吐、内存收益须另测。〔2.7.0 `pydantic/main.py:508–589`、`docs/concepts/json.md:19–53,55–125,192–221`、`HISTORY.md:33,49–58`；2.6.0 `docs/concepts/models.md:431–494`〕
2. **标识与键。**建议运单号用 `StrictStr` 或 `Field(strict=True)`，完整电话也用字符串。保留 `"000123"`，拒绝数值、布尔和非合同类型；不转整数、不猜测补零、不隐式去空白。**本版正式版新增字段级 `coerce_numbers_to_str`，但这里不要启用**：宽松强转不能恢复已丢的前导零，也不要全局放开。缺失、`null`、空串分别立契约。输入默认只认上游合同键，不全局打开 `populate_by_name`；建议 `extra='forbid'` 暴露漂移（库默认忽略额外字段），若兼容未知键，也不得向商家透传。别名只能选取键，不能替代冲突规则；要求拒重复 JSON 键时，须在键被折叠前检查，Python 字典入口不能恢复此前丢失的重复键。同义键冲突在适配/原值检查层显式处理。〔2.7.0 `HISTORY.md:35–37`、`pydantic/fields.py::Field`、`pydantic/config.py::ConfigDict` 的 `extra`、`populate_by_name`、`coerce_numbers_to_str` 条目、`docs/concepts/alias.md:23–203`〕
3. **先判原始精度，再解析。**在共享入口或 `mode='before'` 检查原值：完整且符合合同的带时区时间戳进入精确分支；仅 `YYYY-MM-DD` 的字符串或业务允许的 Python `date` 对象保留日期与精度标记，进入“待补时间／不计分钟”分支（最终接收与否待业务确认）；非法日期、缺值或不合约的时区按契约判为坏单或待补。检查 Python 对象要区分 `datetime` 与纯 `date`，不能把真实 `00:00` 判成日期单。不要把日期提升所得的午夜、默认时区或入库时间当实际签收，也不要把精确字段统一改成 `date`。裸数字和数字字符串默认拒绝；若业务确认 epoch，则显式约定单位，不靠库的秒/毫秒推断。只有精确签收时刻与经确认的计时起点都可用时，才按确认的时区和舍入规则算分钟。**待测：**两路在生产候选模型下的 strict/lax 接受矩阵、纯日期提升结果的时刻及 `tzinfo`、真实午夜和 Python 对象分支；不把库错误码或 strict 开关作精度判据。〔2.6.2 `HISTORY.md:11–13`；2.7.0 `HISTORY.md:82,232,295`、`docs/plugins/conversion_table.py` 的 `date`/`datetime` 条目、`docs/api/standard_library_types.md` 的 `datetime.datetime`／`datetime.date` 条目、`docs/concepts/validators.md` 的 before 校验器说明、`docs/errors/validation_errors.md:368–390`〕
4. **逐单隔离，不混淆坏单与系统故障。**建议非法或截断 JSON、非对象、缺少必填键、错类型、非法时间和不合约的键不进入正常写入、结算或对外分发；可接受的日期待补单单列。逐单捕获 `ValidationError`，用白名单映射 `loc`/`type` 到安全分类，附安全事件标识、来源、批次和契约版本；未知键名本身也可能敏感，不原样记异常、原值、上下文或自定义消息。`hide_input_in_errors` 只作辅助。需重放的原件进受限隔离区，设留存期；确定性坏单不盲重试，补正仍走同一入口且幂等写入/结算。夜间继续处理下一条，批后汇总。验证器内非预期 `TypeError`、依赖故障和序列化失败走故障监控，不计为数据坏单；预期校验失败用不含敏感值的 `ValueError` 表达。ACK、重试与补单覆盖规则待确认。〔2.6.0 `docs/concepts/models.md:389–424,454–480`；2.7.0 `docs/migration.md` 的 “TypeError is no longer converted to ValidationError in validators”、`pydantic/config.py::ConfigDict.hide_input_in_errors`、`pydantic/main.py::BaseModel.model_validate_json`〕

## 三、两份 JSON 与删码判断

| 输出 | 建议实现 |
|---|---|
| 客服导出 | 经权限校验后，从内部规范回执构造独立客服 DTO，保留完整电话和内部备注。用 `model_dump_json()`；是否开启 `by_alias=True` 取决于客服键名合同，不能默认继承商家格式。导出权限、审计和存储限制留在应用层。 |
| 商家接口 | 通过正向字段清单构造独立商家 DTO，嵌套对象也按清单投影。电话号码在投影时已按确认口径取后四位，DTO 不含全号、内部备注或原始载荷。短号/空号规则未定前失败关闭，不直接切片把短号原样返回。用 `model_dump_json(by_alias=True)` 输出小驼峰 JSON 文本；由框架编码时传 `model_dump(mode='json', by_alias=True)` 的对象，不二次编码文本。 |

- **常规改名可删，例外映射保留。**内部 `waybill_no`；入口 `ConfigDict(alias_generator=AliasGenerator(validation_alias=str.upper))` 接 `WAYBILL_NO`；商家 DTO 配 `AliasGenerator(serialization_alias=to_camel)`，输出 `waybillNo`。同一模型也能分别配两个方向，但不要直接把入口模型 dump 给商家。两类 dump 都默认 `by_alias=False`。缩写、数字、旧拼写、撞名及嵌套键逐项验证；例外用显式 `Field(validation_alias=..., serialization_alias=..., alias_priority=2)` 配需要的方向，优先级 `1` 允许覆盖。获批的旧键可用 `AliasChoices`／`AliasPath`，仍须定义双键冲突。生成器不递归重写任意字典。仅在键名快照与冲突回放一致后，删除惯例改名循环和重复别名声明。〔2.7.0 `docs/concepts/alias.md:23–203`、`pydantic/aliases.py::AliasGenerator`、`pydantic/alias_generators.py::to_camel`、`pydantic/main.py:290–391`〕
- **通用 JSON 拼装可删，脱敏规则和授权不能删。**默认格式一致后交给 dump；保留必要的合同格式转换，可移到相应 DTO 的字段 serializer。和 2.6.0 不同，2.7.0 两种 dump 都支持 `context`，字段 serializer 可读 `info.context`；也支持 `@field_serializer('*')`，并新增泛型 `Secret`。这些适合表达格式，不是权限边界：上下文可缺失或传错、两路都是 JSON、全字段 serializer 也不等于字段白名单；`SecretStr`/`Secret` 不自动实现“客服明文、商家后四位”。共享模型的 `Field(exclude=True)` 也不是受众开关，调用端 `include` 不能恢复该字段。将重复脱敏集中到商家投影可行，但要先证明日志、缓存、错误响应、嵌套对象和默认 dump 没有旁路。〔2.6.0 `pydantic/main.py:281–369`；2.7.0 `HISTORY.md:20–37`、`pydantic/main.py:290–391`、`docs/concepts/serialization.md` 的 “Serialization Context”（877 行起）、字段级排除及自定义 serializer 小节〕
- **不要开启商家鸭子类型序列化。**2.7.0 的运行时 `serialize_as_any` 默认 `False`，为 `True` 可按实际类型输出子类字段；还要查字段上的 `SerializeAsAny`、`Any`、额外字段、透传原字典及覆盖 dump 默认值的基类/框架封装。默认值不是授权保证，根本保护是商家模型没有敏感数据。正式版 `warnings` 可用 `'error'` 把序列化警告升为错误，建议候选回放开启，生产可在确认故障处理后采用；警告策略不是泄漏检测。〔2.7.0 `HISTORY.md:29–37`、`pydantic/main.py:290–391`、`docs/concepts/serialization.md:449–500,531–544,597–618`〕
- **如果仍有 V1 调用点：**用 `model_validate` 替代 `parse_obj`，JSON `parse_raw` 改 `model_validate_json`，非 JSON 先按协议加载；`.dict()`/`.json()` 改 `model_dump()`/`model_dump_json()`；`allow_population_by_field_name` 对应 `populate_by_name`，但入口不要为迁移而无条件开启。逐项核对旧 `json_encoders`，相同才删，合同差异迁入 DTO serializer。〔2.7.0 `docs/migration.md` 的 “Changes to pydantic.BaseModel”／“Changes to config”；1.10.15 `HISTORY.md:1–5`〕

## 四、上线前回放（清单，未执行）

用合成或脱敏样本对照**实际旧锁档与 2.7.0 候选锁档**。同合同样本走两路，记录接收／拒绝／待补、规范值、错误分类、是否计费及实际发出的两份 JSON。下列是待验证的预期，不是运行结果。

- **入口与标识（第二区 1–2）：**`"000123"` 保零；数字、布尔、Python `bytes`、空白、缺失、`null`；错大小写、批准/未批准旧别名、同义双键、重复 JSON 键、未知字段、数组/标量根、坏 JSON，以及“截断但已有所有必填字段”的 JSON。若有其他宽松数值字段，补带空白的数值字符串；2.7.0 记录了转 `int`/`float` 前修剪空白的变化，不应用它清洗标识。〔2.7.0 `HISTORY.md:33–47`〕
- **时间与财务（第二区 3）：**纯日期、真实午夜、带 `Z`／偏移的同一时刻、无时区、字典 `date`／`datetime`、非法日历日、epoch 秒/毫秒及边界、数字字符串、跨日和适用的夏令时歧义、负时差及舍入边界。断言纯日期不结算、真实午夜不误判，并核查旧版日期提升留下的数据是否需要业务审查。若输出 `timedelta`、联合字段或计算字段，补时长格式、联合／默认值及 `exclude_none` JSON 快照；优先输出合同明确的分钟字段，不依赖库默认时长文案。〔2.7.0 `HISTORY.md:46,82,96,152,184,206,249`〕
- **输出与旁路（第三区）：**带前导零、国家码、分隔符和分机的电话、短号/缺号、独特备注标记；检查客服全号与备注、商家仅批准的小驼峰键和正确后四位。覆盖子类/嵌套/额外字段、缩写或数字别名、计算字段、空值与缺键、上下文缺失或错误、实际框架编码，以及错误响应、日志和缓存。对子类携带敏感字段的样本，核对最终商家路径没有开启鸭子类型透传；不只比对顶层键。
- **异常与幂等（第二区 4）：**批中坏单后跟好单、截断推送、重复推送、夜间补单与推送同一事件、补正重放、系统故障或序列化失败。验证坏单不中断全批、补正不会重复写入或结算、故障不误记为业务坏单，确认 ACK 和隔离行为符合约定。

**建议放行门槛：**两个运行环境锁档已核对，差异逐项获批；无运单号变形、日期误计费或商家泄漏；逐单错误与重放可控；旧锁和应用配置可回退且不重复结算。未满足前不要删除兼容和防泄漏保护。

## 五、业务方须拍板

1. **财务／运营：**仅日期是拒收、待补还是允许独立估算？补正来源、期限及未补回执是否展示；计时起止事件、时区／夏令时、舍入、负时差、重算及旧数据处理。估算不得伪装成实际签收。
2. **承运商／数据接口：**运单号字符集、长度及历史数值单补救；时间格式和 epoch 单位；历史别名、未知键、同义及重复键政策；ACK 时点、幂等键、补单覆盖顺序、重试和隔离留存。
3. **客服／商家／隐私：**客服键名、授权与审计；商家字段白名单、电话后四位如何处理国家码/分隔符/分机、短号/空号和缺键/null 规则、待补日期怎样展示。无论其它事项是否定稿，商家不得获得完整电话或内部备注。
