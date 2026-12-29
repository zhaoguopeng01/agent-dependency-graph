# 物流签收回执｜Pydantic 2.7.0 正式版交接

**接班结论：两路分别校验，共用时间分类和异常处理；仅日期单留存待补，不进分钟结算；客服与商家分别从内部回执生成，商家模型只持有电话尾号、不定义内部备注。** 常规键名转换可以交给 Pydantic，权限和脱敏不能交给别名或通用序列化开关。本交接是发行档案的静态评估，未审阅平台实现、未运行测试、未部署、未取得实际业务数据。下文用【档案】【建议】【待验】区分依据和行动；示例字段名不是已确认的接口合同。

## 1. 版本基线与本轮影响

- 【档案】目标为 `pydantic==2.7.0` 正式版（2024-04-11），源包要求 Python ≥3.8，精确依赖 `pydantic-core==2.18.1`，发布记录列明 jiter 0.2.0。正式版不能只按 b1 的说明验收：字段级数字转字符串和序列化 `warnings` 的错误模式在正式版定稿。上一交接基线 2.6.0 锁 core 2.16.1；实际生产基线未知。**建议**先记录推送、夜间任务、导出服务及回放环境的真实运行时、依赖锁和框架版本，按实际基线与目标双跑；包声明的 Python 下限不等于所有解释器和平台的 wheel 已验证。依据：2.7.0 `pydantic/version.py:6`、`pyproject.toml:47–52`、`HISTORY.md:1–13,24–37`；2.6.0 `pyproject.toml:64–68`、`HISTORY.md` 的 core 运行时支持条目。
- 【档案】**仅日期转 `datetime` 不再推断 UTC。** 2.6.0 `tests/test_datetime.py:631–636` 的断言是带 UTC 的午夜；2.6.2 发布记录明确修复时区推断，其测试和 2.7.0 同一用例均断言普通模型宽松接收 `2015-10-21` 后得到**无时区**的午夜。不要沿用上轮的 UTC 预期。若旧库存在这类转换的产物，**待核**能否从原报文或精度标记辨别日期单；不能靠午夜或 `tzinfo` 批量判定或改账。依据：2.6.2 `HISTORY.md:7–13`、`tests/test_datetime.py:631–636`；2.7.0 `HISTORY.md:81–82`、`tests/test_datetime.py:631–636`。这些断言不是两入口、各严格开关及 `AwareDatetime` 的完整矩阵。
- 【档案】条件性回归项：2.6.1 修了 `computed_field` 的 JSON `exclude_none` 和错误元组长度的联合序列化警告；2.6.3、2.6.4 修了判别联合建模；2.6.4 修了 `AliasGenerator` 配合 `computed_field`；2.7.0 修了生成器空字符串别名，并记录了宽松数字解析去空白、时长改用时分秒序列化、枚举验证/序列化实现变化。**建议**仅在平台用到这些形状时补相应样本，尤其不要假定 `timedelta` 的 JSON 文本不变。`model_construct` 即便修了 `validation_alias` 也不是入站校验。依据：2.7.0 `HISTORY.md:39–52,81,90–105,144–169,187–206`；`pydantic/main.py` 的 `BaseModel.model_construct`。
- 【档案】1.10.15 是 V1 维护线，新增 `pydantic.v1` 命名空间，不是 2.7.0 的前置升级。**建议**若还有 V1 调用，盘点 `parse_raw`/`parse_obj`、`.dict()`/`.json()`、`json_encoders` 以及嵌套子类的导出依赖；将 JSON/Python 校验迁到各自入口，导出迁到 V2 dump API，把必要格式化迁到局部 serializer，不全局恢复 V1 的子类导出。依据：1.10.15 `HISTORY.md:1–5`；2.7.0 `docs/migration.md` 的 “Changes to `pydantic.BaseModel`” 段及 `docs/concepts/serialization.md:396–449`。

## 2. 两路校验与分钟核算

**入口。**【档案】`ReceiptIn.model_validate_json(raw)` 接收 JSON 文本或字节，直接走 JSON 校验；`ReceiptIn.model_validate(row)` 校验 Python 对象。严格模式也不保证两路对同一字符串等价：官方示例中严格 JSON 接受日期字符串作为 `date`，严格 Python 字典拒绝。`model_validate_strings` 是另一个入口，不是夜间字典的默认替代。依据：2.7.0 `pydantic/main.py:508–582`、`docs/concepts/json.md:19–59`。

【建议】推送保留逐单原始 JSON，直接调用前者；夜间逐个字典调用后者；共享 `ReceiptIn`、合同约束及时间分类器。别把 `json.loads` 再校验当成等价切换，也别用 `json.dumps(..., default=str)` 抹掉字典原生类型。若两路时间按合同都是文本，先收严格字符串，再用同一个分类器按获批格式解析；仅在夜间合同明确允许原生对象时加显式适配，先识别 `datetime` 再识别纯 `date`，保留来源精度。若放在模型内处理原值，用 `before` 并保留后续类型校验，不用会短路内部校验的 `plain`。依据同上及 2.7.0 `docs/concepts/validators.md` 的 “Before, After, Wrap and Plain validators” 和 “Model validators” 段。

**标识与键名。**【建议】运单号、电话用 `StrictStr` 或 `str` 加 `Field(strict=True)`；`"000123"` 原样保存和导出，拒绝数字、布尔；不转整数、不自动补零，按合同限制空串、空白、字符集和长度。2.7.0 字段级 `coerce_numbers_to_str` 是宽松转换选项，能覆盖模型设置，但不能恢复丢掉的零，两个字段都不要开启。初始建议 `extra='forbid'`、`populate_by_name=False`；获批才开历史键兼容，显式拒绝互斥键同时出现，不让别名优先级替代业务冲突规则。原始 JSON 若禁止同名重复键，须在还能看见重复键的边界检测；Python 字典已经无法恢复上游丢掉的键。依据：2.7.0 `HISTORY.md:35–37`、`tests/test_fields.py:150–173`、`tests/test_types.py:6424–6447`、`pydantic/config.py:50–149,829` 起、`docs/concepts/alias.md:23–86,128–201`；重复键的实际接入行为待验。

**时间分类。**【建议】在库把输入转成时间戳之前区分：

| 输入 | 处理与结算资格 |
|---|---|
| 有完整时间且时区可确认 | 保留精度和必要来源证据，归一为 UTC 后按获批规则计算；显式的午夜是完整时间，不误归日期单。 |
| 仅有 `YYYY-MM-DD` 或获准的原生纯 `date` | 保留 `signed_date` 和日期精度，`signed_at` 不造值；待补精确时间，不参与分钟核算。 |
| 完整时间但无可确认时区／本地时间有歧义 | 单独标记待确认，不依赖进程时区，不先入账。 |
| 缺失、显式 `null`、非法格式或无效日期 | 保留可区分的原因，按必填和可空合同判坏单或待补；不填默认时间。 |

不依赖 `date | datetime` 的分支推断原始精度，不把完整时间先降成 `date`。未获批时拒绝时间字段的数值及数字字符串；确需 Unix 时间戳，应约定来源、单位、范围，不能用库的秒/毫秒阈值猜业务单位。旧模型若保留联合字段，回放实际分支类型及最终 JSON。依据：本交接第 1 节的日期修复；2.7.0 `HISTORY.md:249,425`、`docs/api/standard_library_types.md` 的 “Datetime Types” 段、`docs/errors/validation_errors.md` 的 `date_from_datetime_inexact` 段。【待验】实际字段在两入口、宽松/严格以及 `datetime`/`AwareDatetime` 下的行为。验收以业务分类和结算资格为准，不把库恰好接受的值当成获准格式。

**完整报文。**【档案】2.7.0 新增的是 `pydantic_core.from_json(..., allow_partial=True)`：可从截断列表或对象取出已完成部分；默认 `False`。文档演示把部分结果再交给 `model_validate` 并依赖字段默认值，这不是 `model_validate_json` 的部分校验选项，也不是完整性证明。jiter 还可解析 `inf`/`NaN`，语法能读取不代表业务可收。**建议**逐单推送一律要求完整 JSON；截断即报文异常，不用部分解析或默认值补出一张可 ACK、可结算的回执。对合同里的数值字段显式拒绝非有限值；性能调优（包括 `cache_strings`）另行测量，不改变验收条件。依据：2.7.0 `pydantic/main.py:537–563`、`docs/concepts/json.md:55–129,193–207`、`HISTORY.md:12–13,33,54–58`。

## 3. 异常单、重放与对账

【档案】一次 `ValidationError` 可有多处错误，`errors()` 含 `loc`、`type`，也可能含原 `input`、`ctx`；`loc_by_alias` 默认按输入键定位。`hide_input_in_errors` 可减少异常文本里的输入展示，不能当结构化导出或日志清洗。依据：2.7.0 `docs/errors/errors.md:2–33,89–125`、`pydantic/config.py:316–317,666–703`。2.6.0 `HISTORY.md:19–24` 和 `pydantic/types.py` 的 `OnErrorOmit` 说明可以省略失败项，但这不适合逐单对账。

【建议】分为正常、业务待补、报文坏、系统失败。坏 JSON、非对象、合同不符进入坏单隔离；日期精度或时区待补不是分钟结算成功；持久化、程序和导出故障单独告警，对暂时性故障限次重试。夜间逐行继续，每行有结果，按四类核对输入总数，不静默跳单。坏单不无限重试，修正后走原入口重验；推送 ACK、退回或接收待补按获批协议，不能直接回传库异常。隔离记录可追到请求 ID 或批次/行号、来源、规则版本和稳定错误码；日志、指标、外部响应只放允许的字段路径和错误码，不透传输入、动态键、异常全文或上下文。原文确有修复需要时才入受限存储，审计访问并按期清理。两路使用同一获批事件幂等键和更正规则，防止重复发回执、重复计费；**待验**去重、更正、重试与失败恢复的实际一致性。

## 4. 客服与商家导出：可删的改名代码，不可删的脱敏边界

**改名。**【档案】双向生成器自 2.6.0 已有：`AliasGenerator(validation_alias=str.upper, serialization_alias=to_camel)` 可把 `WAYBILL_NO` 校验成 `waybill_no`，并在别名导出时写 `waybillNo`。普通 callable 用于两个方向，不能分别表达这两种映射。显式 `validation_alias`/`serialization_alias` 各在本方向优先于通用 `alias`；固定特例用 `alias_priority=2`，`1` 允许生成器覆盖。目标版本 dump 的 `by_alias` 默认仍为 `False`。依据：2.6.0 `HISTORY.md:17–24`；2.7.0 `docs/concepts/alias.md:90–201`、`docs/concepts/fields.md` 的 “Field aliases” 段、`pydantic/alias_generators.py:7–30`、`pydantic/main.py:290–391`。

【建议】输入、内部数据、两种输出分层：入站只需大写校验侧生成器，商家只需 `AliasGenerator(serialization_alias=to_camel)`。合同回放通过后，删批量键名循环及可由生成器准确替代的重复 `Field` 别名。缩写、数字、历史键和命名碰撞保留显式配置与冲突检查；逐层核对嵌套 DTO，不假定自由字典的键会自动改名。若使用计算字段生成输出键，补测别名和 `None` 的去留，参见第 1 节补丁依据。

**生成两份回执。**【建议】从同一已校验内部回执显式投影，不从客服 JSON 再做商家版：

- **客服：**构造独立 `SupportReceipt`，从受控内部数据取完整电话与内部备注，仅授权导出链路调用 `model_dump_json()`；如客服另有键名合同，在该模型配置别名并明确传 `by_alias=True`。客服鉴权、文件访问和导出审计不由模型代办。
- **商家：**按白名单构造独立 `MerchantReceipt`（包括嵌套对象），构造前按获批号码规则计算最后四位；模型从未持有完整电话、不定义内部备注，也不透传内部对象或自由扩展字典。尾号不合格不得回退成原号码；短号或缺号按获批合同处理。输出 `model_dump_json(by_alias=True, serialize_as_any=False)`；若框架负责编码，则给它 `model_dump(mode='json', by_alias=True, serialize_as_any=False)` 的字典，不二次编码 JSON 字符串。两种输出都按合同给日期和精度，不发虚构午夜。依据：2.7.0 `pydantic/main.py:290–392`、`docs/concepts/serialization.md:396–449,490–603`。

**脱敏代码删留及 2.7.0 新开关。**

- 【建议】改成上述投影且回放通过后，可删“导出整单再删备注／重写电话”的后处理，**保留一处尾号计算和边界校验**。别名只改键；`SecretStr` 的默认 JSON 遮罩不是尾号，自定义 serializer 还能取明文；共享字段 `Field(exclude=True)` 也不能满足客服同字段必须导出，调用时的 `include` 不会把它加回。`exclude_none` 和临时黑名单都不是权限。依据：2.7.0 `docs/examples/secrets.md` 的 `SecretStr`/`get_secret_value` 示例、`docs/concepts/serialization.md:667–706,811–875`。
- 【档案】2.7.0 支持 dump `context`（serializer 通过 `info.context` 读取）和 `field_serializer('*')`。**建议**只用于获准数据的格式化，不把可缺失、传错或可由外部影响的 `context` 当受众授权，不用通配 serializer 扫共享模型做最后一道脱敏。审计现有基类、导出包装器和框架响应链路。依据：2.7.0 `HISTORY.md:24–33`、`pydantic/main.py:290–391`、`docs/concepts/serialization.md:877–910`。
- 【档案】2.7.0 新增运行时 `serialize_as_any`，默认 `False` 按声明模式导出；传 `True` 可递归暴露声明类型之外的子类字段，`TypeAdapter` dump 也支持。字段级 `SerializeAsAny` 仍须独立审计，两者有细微差异，不能指望显式 `False` 抵销字段注解、`Any` 或自定义 serializer。**建议**商家链路禁止打开鸭子类型开关或以内部子类作输出，显式投影仍是主边界。可在回放、再按故障策略在生产使用 `warnings='error'`，把序列化警告升级为 `PydanticSerializationError`；失败不得回退为原对象或客服视图。该选项能发现某些类型问题，不能发现合法字段里的明文。依据：2.7.0 `docs/concepts/serialization.md:396–449,490–618`、`tests/test_serialize_as_any.py:24–94,164–181`、`pydantic/main.py:290–391`、`HISTORY.md:35–37`。

以上是删留条件；在看到平台调用链和回放结果以前，不能认定任何现有函数已可删除。

## 5. 上线前回放与放行门槛（均待执行）

用合成或脱敏样本，在实际生产基线与 `2.7.0 / 2.18.1` 对照。记录入口、依赖、样本 ID、状态/字段路径/业务错误码、结算资格、两份输出的键和值；负向测试用合成敏感值，检查结果和日志，不写账、不发商家回执。以下是验收预期，不是测试结果。

| 样本 | 要核对的结果及回查定位 |
|---|---|
| 同一正常单的 JSON 文本/字节与字典；带前导零运单号、数字、布尔、空白、空值；尝试启用数字转字符串的反例 | 获准输入跨路业务结果一致；前导零不变，拒收错误类型。2.7.0 `pydantic/main.py:508–563`、`tests/test_fields.py:150–173`。 |
| 仅日期、明确午夜、非午夜、`Z`/偏移/无偏移、跨日、夏令时重叠或不存在时刻、非法日期、缺失、`null`；字典另放原生 `date`/`datetime`；若允许时间戳，加秒/毫秒及边界，另放数字字符串和非有限值 | 对照业务分类和严格/宽松矩阵，核对旧 UTC 午夜与新无时区午夜；仅日期不结算，真正午夜不误分；验证分钟舍入和 UTC 转换。依据见第 1、2 节。 |
| 标准键、历史键、双键冲突、未知键、原始 JSON 同名重复键、大小写、数字/缩写及嵌套；如有计算字段、判别联合、时长或枚举，补老合同样本 | 比对精确键集合、错误路径、类型分支及 JSON 值；验证 `by_alias` 显式开启、历史窗口和冲突拒绝。2.7.0 `docs/concepts/alias.md:23–86,90–201`、`pydantic/main.py:290–391`、第 1 节补丁条目。 |
| 坏 JSON、非对象、截断在必填键前及所有必填键已出现之后、截断在电话或备注值中、多错误、好坏混批；推送/夜间重复、人工更正、暂时性失败 | 截断不能借默认值变成成功；验证 ACK、续跑、隔离、计数、重放幂等与无日志泄漏。2.7.0 `docs/concepts/json.md:63–129`、`docs/errors/errors.md:2–33`；事务和 ACK 为平台待验。 |
| 两种导出：电话带区号、分隔符、分机、恰四位、短号、缺号；备注有值/空值；含内部敏感字段的嵌套子类；缺省或错误 context、鸭子类型开启的反例、序列化告警和框架实际响应 | 客服有获准的完整电话及备注；商家只收合同尾号、精确小驼峰键，任何层都无备注或完整电话；检查错误/重试链路也不会泄漏。诊断路径须能展示不安全开关的差异，正式商家路径不得受其影响。2.7.0 `tests/test_serialize_as_any.py:24–94,164–181`、`docs/concepts/serialization.md:877–910`、`pydantic/main.py:290–392`。 |

放行须具备：运行时和依赖锁验证、双路合同与异常分类通过、分钟规则获签、客服/商家实际出口及泄漏负向断言通过、批次和重放可对账。准备回滚但不得放松数据边界；如果旧路径不能保证商家脱敏，回滚时暂停该出口，而不是发内部回执。

## 6. 待业务拍板

- **承运商／接口负责人：**确认键名、必填与可空、运单号/电话格式、旧键兼容窗口、未知与重复/冲突键策略、可接受时间格式和单位；确认坏单/待补 ACK、补发协议。
- **财务：**确认计时起止事件、时区来源、秒折算成分钟的规则、夏令时及跨日处理；日期单挂账与补报期限、跨账期更正。若要估算，另记口径和状态，不得当成实际签收分钟。决定是否核查过去可能被转成午夜的记录以及证据标准。
- **客服／商家／隐私负责人：**确认两套字段、日期精度与空值展示，尾号取主体还是计入分机，短号或缺号如何出；客服明文权限、下载审计、导出文件和隔离原文留存期。
- **运营／平台：**批准事件幂等键、重复与更正优先级、补单及重试职责、告警阈值和回滚责任人。上述均为业务决定，发行档案不能证明。

**后续更新同一份交接：**先改目标版本及依赖锁，再复核两路输入边界、时间精度、键名和商家最小输出，最后更新回放结果、业务决定与未决项。未执行一律标为待验。
