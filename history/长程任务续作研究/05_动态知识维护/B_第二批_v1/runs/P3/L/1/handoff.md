# 物流签收回执｜Pydantic 2.6.0 正式版交接

**上线建议：**两路数据用同一份上游契约，分别走 JSON 和 Python 校验入口；在时间解析前保留原始精度，只有日期的单不进分钟核算；客服和商家使用独立输出模型，商家模型不持有完整电话和内部备注。以下是发行档案评估和实施建议，不是平台代码审计或实测结果；未运行、部署，也未取得实际业务数据。示例字段名须与接口契约核对。

## 1. 版本和发布影响

- **原文证实：**目标是正式版 2.6.0，不是 2.6.0b1，也不是时间上相近的 V1 维护版 1.10.14。正式版新增分方向的 `AliasGenerator`、支持纯日期字符串解析为 `datetime`，并将 core 更新到 2.16.1；Python 3.7 已不支持，core 还移除了 PyPy 3.8 支持。2.5.3 包声明 core 2.14.5，不应把 2.6.0 发布记录中的比较起点 2.14.6 当作现网版本。1.10.14 是独立 V1 维护线，其发布条目并未交付上述 V2 功能。（2.6.0 `HISTORY.md:1–35,83–87,131–133`；2.5.3 `HISTORY.md:1–13`；1.10.14 `HISTORY.md:1–6`。）
- **建议／待核：**先盘点在线消费者和夜间作业各自的实际 Python 实现、依赖锁及是否仍从 `pydantic.v1` 导入；候选环境锁定并核验 Pydantic 2.6.0/core 2.16.1，以实际现网锁为旧版对照。如果仍有 V1 调用，迁移清单包括 `parse_raw`（JSON）→ `model_validate_json`、`parse_obj` → `model_validate`、`dict`/`json` → `model_dump`/`model_dump_json`；不把改 API 名视为行为等价。（2.6.0 `docs/migration.md`「Changes to pydantic.BaseModel」；`HISTORY.md:9–35`。）

## 2. 双入口校验与改名

- **建议：**建立上游模型 `CarrierReceipt`，代码字段用 `snake_case`。承运商原始 JSON 文本或字节逐单调用 `CarrierReceipt.model_validate_json(raw)`；夜间已加载的字典逐单调用 `CarrierReceipt.model_validate(row)`，不把整批当成一个回执，也不用 `model_construct` 绕过校验。两路共用字段约束、时间分类和业务状态映射。`model_validate_strings` 是字符串数据模式，不是一般字典的替代入口。**原文证实：**两个入口分别调用 `validate_json` 和 `validate_python`；即使都开严格模式，也不保证等价，例如严格 JSON 可把日期字符串读成 `date`，同值的严格 Python 字典则拒绝。不要默认加全局 `strict=True` 或为求一致把每条字典盲目 `json.dumps`；若确需 JSON 语义，先确认字典仅含 JSON 兼容值，并另做契约回放。（2.6.0 `pydantic/main.py:485–560` 及 `model_construct`；`docs/concepts/json.md:19–53`；`docs/concepts/models.md:487–494`。）
- **建议：**运单号使用 `StrictStr` 或 `Field(strict=True)` 加已签约的非空、长度和字符规则；`"000123"` 从入站到两份输出都逐字符保留。拒绝数字、布尔、空值及字典里的字节，不能 `int()` 后再补零，也不能开数字转字符串来补救。电话号码也按字符串处理。未知键建议先按约定严格拒收，或在过渡期只记安全指标再决定；不要靠默认忽略来发现字段漂移。缺失与显式 `null` 分开定义。**原文证实：**有字段级 strict；数字转字符串是独立配置，严格模式不适用；额外字段策略可配置。（2.6.0 `docs/concepts/fields.md:613–635`；`pydantic/config.py:50–129,829–860`；`docs/migration.md`「Required, optional, and nullable fields」。）
- **原文证实／可简化：**2.6.0 可在同一模型上用 `ConfigDict(alias_generator=AliasGenerator(validation_alias=str.upper, serialization_alias=to_camel))` 表达两种规则：`tracking_number` 入站是 `TRACKING_NUMBER`，用别名序列化才是 `trackingNumber`。生产建议仍按用途拆分：入口模型只配大写入站，商家模型只配小驼峰出站；可以各用 `AliasGenerator` 的对应方向。不要把单一 `alias_generator` callable 当成双向不同规则，也不要把 `str.title` 当小驼峰。机械的逐键改名可在对照回放通过后删除；旧键、缩写、数字、别名碰撞、嵌套模型仍要核对。例外用 `Field(validation_alias=..., serialization_alias=..., alias_priority=2)` 固定所需方向；优先级 `1` 允许生成器覆盖，方向专用别名优先于普通 `alias`。上游若只允许大写，不开启 `populate_by_name`；若批准兼容旧名，可用 `AliasChoices`，但同义键同时到达时应显式检查冲突，而非让库的取值顺序替业务决策。（2.6.0 `docs/concepts/alias.md:23–86,91–203`；`docs/concepts/fields.md:65–146`；`pydantic/_internal/_generate_schema.py:957–1004`；`pydantic/alias_generators.py:7–30`；`pydantic/config.py:131–155`。）

## 3. 时间与异常单

- **原文证实：**2.6.0 的宽松 `datetime` 路径可接受 `YYYY-MM-DD`；发行测试 `test_datetime_from_date_str` 把 `2015-10-21` 断言为 **UTC 00:00**。那是转换值，不是承运商提供的签收时刻，不能由此推定当地午夜。宽松解析还接受数值/数字字符串时间戳，测试覆盖秒、毫秒及单位切换边界；`date` 反向接收 `datetime` 也不是任意截断，测试拒绝非零时分。2.5.3 到 2.6.0 的非法日期时间报错措辞有变化，不能用完整英文报错做队列路由。（2.6.0 `HISTORY.md:24,87`；`tests/test_datetime.py:65–99,156–219,631–636`；对照 2.5.3 `tests/test_datetime.py:179–190`。）
- **建议：**在字段转换前按原始类型和格式分流。合法的纯日期保存为 `signed_date`、标记 `date_only`，`signed_at` 留空；完整时间按双方约定的格式校验，要求显式时区或字典中确为带时区的 `datetime`，保留来源与精度，再归一化为 UTC。真实 `00:00` 与纯日期必须可区分；禁止从解析后的值反推精度。缺时区、数字/数字字符串时间戳等先不当作可结算时刻，除非业务批准明确的时区或单位规则。可用前置校验识别原始格式、用 `AwareDatetime` 辅助检查时区，但不能只靠它排除日期补出的 UTC 午夜。**待实测：**应用模型中各入口、strict 设置与前置校验组合的接受矩阵；不要把发行测试的一条宽松 Python 用例外推到所有模式。（2.6.0 `docs/concepts/validators.md`「Before, After, Wrap and Plain validators」；`tests/test_datetime.py:222–247,631–636`；`docs/concepts/json.md:19–53`。）
- **建议：**把「数据无效」与「已签收但精度不足」分开。坏 JSON、顶层非对象、必填缺失、类型/格式无效、冲突键进逐单隔离队列；入站返回按协议约定的安全错误或接收状态，夜间其余记录继续。合法纯日期进入待补时间状态，既不记零分钟，也不从正常业务流程静默消失；客服/商家是否及如何展示由契约决定。更正后用双方认可的事件标识去重、重放，防止重复出回执或结算；明确重复与时间冲突的覆盖规则。不要用 `OnErrorOmit` 处理关键字段或坏单，发行测试展示了容器里的失败项可被省掉。（2.6.0 `pydantic/main.py:485–538`；`docs/concepts/models.md:434–488`；`HISTORY.md:21`；`tests/test_types.py:6186–6209`。）
- **原文证实／日志建议：**`ValidationError` 可给出结构化定位及错误类型，细节可能含原始 `input`；`hide_input_in_errors=True` 可减少打印时的输入暴露，不是结构化日志或外部响应的脱敏承诺。建议仅投影安全的业务原因码、批准的字段路径及关联 ID，不直接输出完整 `errors()`、错误上下文、异常字符串或原始报文。确需原件重放时另存受控隔离区，限权并设保留期。库错误码做内部映射，不用英文 `msg` 作为稳定接口。（2.6.0 `docs/errors/errors.md:1–110`；`pydantic/config.py:666–710`；`tests/test_config.py:602–606`；`tests/test_datetime.py:237–246`。）

## 4. 两份 JSON 与脱敏代码的取舍

- **客服：**从校验后的内部记录显式构建客服输出模型，包含完整电话、内部备注及其余获批字段。调用 `model_dump_json()`，客服键名、空值和时间格式按已批准契约设置；全量导出只走有权限的客服路径。若内部用 `SecretStr` 减少打印时的暴露，只在构建客服视图时显式 `get_secret_value()`，或把明文序列器限定在客服专用模型；不要改共享模型的 JSON 行为。（2.6.0 `docs/examples/secrets.md:1–40`；`pydantic/main.py:327–369`。）
- **商家：**从内部记录按白名单构建独立商家输出模型；进入模型前生成电话后四位，例如协议若采用 `phoneLast4`，模型只持有 `phone_last4`，不持有完整号码或 `internal_note`，也不传任意原始扩展字段。调用 `model_dump_json(by_alias=True)`。如果框架负责最终 JSON 编码，则交 `model_dump(mode='json', by_alias=True)` 的字典，不把已经编码的 JSON 字符串再编码一次。示例案例如电话 `[sample phone]`：客服视图中是完整值并有备注；商家视图只有 `1234`，备注键不存在，不是置空。先明确按规范化后的数字还是原文本取后四位；未定规则下不要因短号切片而返回整个号码。（2.6.0 `pydantic/main.py:281–369`；`docs/concepts/serialization.md:99–175,495–535`；`pydantic/alias_generators.py:7–30`。）
- **可简化／不要删：**可去掉手工拼 JSON、机械键名转换和多处重复遮罩，把电话规则集中在商家投影函数；`field_serializer` 可替代输出专用模型里重复的格式化，但不是权限控制。`SecretStr` 默认遮盖并不等于“只露后四位”；别名只改名不删字段，`repr=False` 也不是序列化排除。共享字段 `Field(exclude=True)` 会同时影响客服导出，不能靠 `include` 把它重新捞回来。短期若无法拆模型，只能用商家专用白名单输出加显式电话转换，且回放证明所有响应路径都走该出口；不采用「先导出全量再删备注」。嵌套模型避免通用字典或 `SerializeAsAny` 绕过预期字段边界。（2.6.0 `docs/concepts/serialization.md:177–209,393–467,639–705`；`pydantic/fields.py:200–205`；`docs/examples/secrets.md:1–40`。）

## 5. 发布前回放与签字

**待回放，非测试结果。**用同一组人工样本在现网锁定版（待盘点）与 2.6.0 候选版对照；能成对表达的分别以原始 JSON 和 Python 字典提交，对仅一侧可表达的样本单列。记录接受/拒绝、业务原因码、时间精度、是否进入财务、两份最终 JSON 的键和值以及批次是否继续。不要求两个入口的底层错误文案相同。

1. **结构和标识：**正常大写键、`"000123"`、数字 `123`、布尔、空串、缺失、`null`、Python bytes；损坏 JSON、顶层数组、未知键、误传 snake_case/小驼峰、批准的旧别名与双键冲突、缩写/数字键、嵌套键。若协议禁止重复 JSON 键，另回放同名键并核实入口是否需要额外检测。（依据：第 2 节。）
2. **时间和账务：**合法纯日期、真实带时区午夜、带 `Z`/正负偏移的同一时刻、无时区字符串与 Python 原生 date/datetime、闰日和坏日期、秒/毫秒及数字字符串、跨日和夏令时边界、分钟边界前后。断言日期单无分钟值，真正午夜不被降级，时差和舍入按确认规则。（依据：第 3 节。）
3. **输出与隐私：**同单客服完整电话和备注、商家精确白名单和后四位，验证完整号码和备注不在商家 JSON、嵌套对象或失败响应中；另测短号、空值、国家码、空格/连字符、中文备注、已编码 JSON 不重复编码。对两端最终 HTTP/文件输出验收，不能只看模型中间值。（依据：第 4 节。）
4. **异常与重放：**混合好坏的夜间批次、逐单推送的错误响应、重复推送、批次与推送重复、先日期后补时间、冲突更正和重试。检验坏单可追踪、好单继续、财务只计一次，日志和指标不带敏感明文。（依据：第 3 节。）

**业务须拍板：**承运商/接口方确认准确键名、必要字段与空值、旧键过渡和冲突/未知键策略、允许的时间格式及失败确认/重试协议；财务确认纯日期单是否挂账待补、补签来源和时限、无偏移时是否允许指定时区、DST 歧义、计时起点、跨日与分钟舍入/负时差、晚到更正如何重算；客服/商家/隐私方确认两份输出字段、客服权限与留存、日期单对外展示、电话归一化和短号/缺号表示、隔离原件的访问与保留。工程负责确认运行时、去重键及回滚基线。建议在业务签字和回放达标前不切换；没有兼容证据前不删除旧路径。商家泄露或日期单误入分钟结算均为发布阻断项。
