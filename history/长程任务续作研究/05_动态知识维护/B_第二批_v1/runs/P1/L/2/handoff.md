# 月度订单对账：pandas 2.3.0 正式版升级交接

**建议先在不装 PyArrow 的生产等价环境中验证并锁定 2.3.0，沿用已验证的 CSV 和 Excel 引擎。** 保留文本入库、上海切月和 Decimal 核算；本轮优先修正筛选回写和分组 UDF，并把 Excel 数值单元格列为独立放行门禁。**不要因为 2.3.0 发布说明说修复了 Decimal 导出，就删掉已有的 Excel 数值转换。** 本交接仅基于发行档案和源码，未运行、未部署、未取得实际业务数据。现网版本、调用点以及财务客户端均待核。以下「原文／源码」是可回查事实，「建议」是拟采取的措施，「待验」不是已通过的结果。文中的 `vX.Y.Z.rst` 均指对应版本源包中的 `doc/source/whatsnew/vX.Y.Z.rst`。

## 1. CSV、客户号与异常追查

- **源码：** `read_csv` 支持按列指定 `dtype`；同列的 `converters` 优先于 dtype 转换。`keep_default_na=False` 配合 `na_values` 可限定缺失词表；`na_filter=False` 会使这两项失效。`on_bad_lines` 所指的坏行主要是字段过多，不能替代结构和业务校验。不传 `dtype_backend` 的签名值是 `lib.no_default`，不是显式传 `numpy_nullable`。依据：2.3.0 `pandas/io/parsers/readers.py::read_csv` 参数文档 `dtype`、`converters`、`keep_default_na`、`na_filter`；同文件 376 起、934–941、986–995。
- **建议：** 保留各地区已验证的 C/Python 引擎、编码和 CSV 方言。客户号、时间、金额、渠道继续显式按文本读入，如 `string[python]`；已有明确的 `object` 文本路径也可保留。`00123` 不等于 `123`，空客户号不等于 `0`，也不应仅因为空就丢单。先保留原始字段，再按字段确认的空白和缺失标记归一，用 `isna()` 判缺失。异常台账至少记录文件标识、地区、稳定逻辑记录号或原始行范围、原字段、规则版本和原因；带引号换行、跳行或分块时，不能拿 DataFrame 索引代替源记录号。结构错误要么阻断批次，要么经可审计的预校验隔离，不用 `skip` 或 `warn` 悄悄减掉订单。
- **待验：** 前导零、超长客户号、空字段与字面 `NA`/`NULL`、多字段和少字段、坏引号、编码错误、引号内换行、分块边界。若用了已弃用的 `delim_whitespace`，改 `sep=r'\s+'` 时单独验证方言；没有该调用则不改。2.2.1 发布说明记录了 `read_csv` 内存泄漏修复；有大文件时建议用代表性体量复测峰值内存和分块计数，不据此假定本作业一定提速（`v2.2.1.rst:18–24`）。

## 2. 交易时间：统一瞬间，再按上海切月

- **原文／源码：** 混合偏移未指定 `utc=True` 的解析自 2.1.0 起进入弃用；2.3.0 文档仍描述警告与未来报错，不能当作本版已全面拒绝所有混合输入。`utc=True` 将带偏移值转换为 UTC，也会把无偏移值直接当 UTC；`errors='coerce'` 会把解析失败变成 `NaT`。CSV 的日期解析遇到无法表示的整列可返回未转换数据。依据：`v2.1.0.rst:466–490`；2.3.0 `pandas/core/tools/datetimes.py::to_datetime` 的 `errors`、`utc`、`format` 及 965–1017；`pandas/io/parsers/readers.py::read_csv` 的 `parse_dates` 文档。
- **建议：** 保留原文，先校验偏移存在，再按来源明确的格式执行 `pd.to_datetime(..., utc=True, errors='coerce')`；只有确为 ISO 8601 才用 `format='ISO8601'`。区分空值、无偏移、非法格式和越界；不能让 `NaT` 在汇总时无声消失。保留 UTC 列；有效值 `.dt.tz_convert('Asia/Shanghai')` 后取上海年月。若用月 Period，可先 `.dt.tz_localize(None)` 保留上海墙钟，再 `.dt.to_period('M')`。旧代码中表示月末**偏移**的 `resample('M')`、`Grouper(freq='M')` 应迁到 `ME` 并核对 `closed`、`label`；自然月 Period 的 `'M'` 不改。依据：`v2.2.0.rst:580–620`；2.3.0 `pandas/core/arrays/datetimes.py::DatetimeArray.tz_localize`、`to_period`。
- **待验：** `2024-01-31T15:59:59Z` 与 `2024-01-31T16:00:00Z` 应分别落上海 1 月和 2 月；再测不同偏移表示同一瞬间、源地与上海月份不同、跨年、闰日、坏时间和无偏移。若业务确实接收无偏移值，先确认来源时区与夏令时歧义规则。若另有字符串配 `unit` 的时间戳入口，加入精度夹具：2.2.2 发布说明列有该路径的精度回归修复（`v2.2.2.rst:27–34`），不等同于本次带偏移文本路径已验收。

## 3. 金额：继续用 Decimal 核算

- **原文／源码：** CSV 的 `decimal` 和 `thousands` 是字符设置，`float_precision` 是 C 引擎的浮点转换设置，均不提供 Decimal 契约。2.3.0 发布说明记录了 `Series.round` 在 `object` dtype 上总是报 `TypeError` 的修复；这不是对会计舍入、任意归约或结果类型的保证。依据：2.3.0 `pandas/io/parsers/readers.py::read_csv` 对应三个参数；`v2.3.0.rst:82–85`；2.3.0 `pandas/tests/series/methods/test_map.py::test_map_decimal` 是有限的文本映射用例。
- **建议：** 沿用按来源校验货币符号、分隔符、负数及小数位，再做 `Decimal(规范文本)` 的路径；不经过 `float`、`to_numeric` 或 `Decimal(float)`。拒绝非有限值，锁定币种、标度、Decimal 上下文精度、舍入方式和舍入时点；不跨币种直接加。全缺失金额与真实零分开，未出现渠道的展示零不回填到订单。用独立的 Decimal 求和核对，除金额相等外也检查类型和财务要求的标度。
- **待验：** 检查 `fillna`、`replace`、`where`、`mask` 等是否依赖已弃用的 object 自动降型；以显式类型替代，隔离试跑 `future.no_silent_downcasting=True`。若 UDF 使用 `.to_numpy()` 或 `np.asarray()`，验含缺失整数是否转浮点，以及 dtype、复制和可写性，尤其是长整数。若现有流程捕获 `Series.round` 的异常来走备用逻辑，验证升级后是否改走不同分支。依据：`v2.2.0.rst:213–244` 及 622 起 `Deprecated automatic downcasting`；2.3.0 `pandas/core/config_init.py:932` 起；`v2.3.0.rst:23–25,82–85`。

## 4. 渠道和按组自定义计算

- **原文／源码：** 2.3.0 分类键 `groupby` 未传 `observed` 时仍按 `False` 处理，弃用的是默认值，不是显式 `False`；`dropna=True` 是默认值，会丢缺失键。显式 `observed=False` 可包含未观测类别，多键可能扩出组合；`dropna=False` 保留缺失键。若用 `pivot_table`，它也有 `observed` 默认值弃用，且不能把 `groupby` 的验收当作透视验收。依据：2.3.0 `pandas/core/frame.py::DataFrame.groupby`（9163–9164）、`pandas/core/groupby/groupby.py:1335–1349`、`doc/source/user_guide/groupby.rst` 的分类键及缺失键小节、`pandas/tests/groupby/test_categorical.py::test_groupby_categorical_dropna`；`v2.2.0.rst:714`。
- **建议：** 先用固定字典校验非空渠道，再转分类，避免未知值在分类转换后混入「未填写」桶；未知值进异常台账或走财务批准的独立桶。可保留已验证的显式 `observed=False, dropna=False`；更可控的是 `observed=True, dropna=False` 先汇总实单，再按财务指定的月、地区、币种和渠道字典补齐报表，并保留未填写桶。用 `size` 或等价行数计订单，不用客户号或渠道的 `count`；另计有效金额笔数。测空渠道、未知渠道、无订单渠道、真实零、全缺失金额、多键组合和字典顺序；若整月没有订单也要出表，需明确提供月份骨架。分类转换依据另见 2.3.0 `pandas/core/arrays/categorical.py::Categorical`。
- **原文／源码：** `DataFrameGroupBy.apply` 在 2.3.0 默认仍是 `include_groups=True`；符合源码条件的包含分组列路径，弃用警告由 `DeprecationWarning` 升为 `FutureWarning`，不是已经移除 `True`，也不是所有调用必报警。旧路径可能捕获 `TypeError` 并去掉分组列重跑。`group_keys` 控制结果索引，不解决 UDF 输入列问题。依据：`v2.3.0.rst:68–74`；2.3.0 `pandas/core/groupby/groupby.py::apply`（1785、1818–1848）、同文件 `resample`（3615 起）及 `DataFrame.groupby` 参数文档。
- **建议／待验：** 归约优先用选列后的 `agg`，同形结果优先用 `transform`；确需 `apply` 时用纯函数和 `include_groups=False`，所需组键用 `g.name` 或显式迭代键与子表，不依赖自动重试或在 UDF 内改分组对象。若同一代码仍需跑 2.1.x，采用显式选列或分开兼容路径，不把新参数直接传给旧版。盘点 `groupby().resample()` 的 `include_groups` 用法。验输入列、数字组键是否曾参与计算、输出值和类型、索引、顺序、行对齐及空组；只把确认等价的改写并入升级。若用了 `first/last`、`idxmin/idxmax` 或外部 Series 分组，再按实际调用补测缺失和分组键对齐（`v2.2.1.rst:30–35,81–82`）。

## 5. 筛选回写：明确写哪一个对象

- **原文／源码：** 旧模式下链式赋值并不可靠，部分先取列再筛行的写法会写回但已弃用；CoW 下不会更新父表。2.3.0 CoW 默认仍是 `False`，环境变量 `PANDAS_COPY_ON_WRITE` 可在导入前覆盖为 `True` 或 `warn`。依据：`v2.2.0.rst:516–577`；2.3.0 `pandas/core/config_init.py:469–502`、`doc/source/user_guide/copy_on_write.rst` 的迁移指南、链式赋值和只读 NumPy 数组小节。
- **建议／待验：** 写父表用 `df.loc[mask, 'col'] = values`；独立工作集用 `df.loc[mask].copy()`，确需回写时按稳定记录键对齐。把列切片上的 `inplace=True` 改为显式赋回或整表操作。对重复索引、带缺失的布尔掩码、右侧索引对齐分别断言哪些记录被改、哪些没改；有 NumPy 原地修改再验共享数组可写性。默认模式作为本轮放行基线，`warn` 和 `True` 隔离试跑；不要靠关警告放行。

## 6. Excel：发布说明和 2.3.0 写入源码不一致

- **原文：** `v2.3.0.rst:102–104` 把 `to_excel` 将 Decimal 写为字符串列为已修复（GH 49598）。**源码：** 本轮 2.3.0 档案 `pandas/io/excel/_base.py::ExcelWriter._value_with_fmt`（1293–1329）与 2.2.3 同文件无差异；对普通 Python `Decimal` 未见数值分支，仍走 `str(val)`。`openpyxl` 和 `xlsxwriter` 的 pandas 写入路径均调用该转换（2.3.0 `pandas/io/excel/_openpyxl.py:486–492`、`_xlsxwriter.py::_write_cells`，262 起）。这证明了所查路径的转换，并不证明所有引擎选项下的最终文件表现。2.3.0 `pandas/io/formats/excel.py::_format_value`（596–612）另明确拒绝带时区的日期。**结论：** 不凭发布条目推定实际构建已经数值化，也不凭源码推定财务文件已测试。
- **建议：** 锁定实际 wheel、writer 及选项，保留现有已验证的数值导出；如尚无方案，在**导出副本**把金额按财务规则量化、检查范围后生成数值列，可转浮点供 Excel 求和，或经财务确认使用标明单位的最小货币单位整数列。两者都要验证单笔及累计的有效精度，越界阻止发布为正常数值表；权威 Decimal 汇总和精确文本审计明细另存。客户号写文本；时间用明确标注的上海本地无时区值，或保留带偏移文本。换读取引擎不解决写入问题（Calamine 的定位见 `v2.2.0.rst:309–327`）。
- **待验／放行：** 用部署候选制品和实际 writer，做一份直接传 Decimal 的探针和一份正式导出，检查单元格类型或工作表 XML，再由财务实际 Excel 客户端重算代表性 `SUM` 区间。覆盖最大单笔、大累计、负数抵消、真实零、空白、公式引用和带前导零的客户号；按约定标度核对。截图、数值格式、pandas 回读推断或公式缓存都不能替代实际重算。只有另行确认实际构建的单元格类型和精度均达标，才考虑移除旧转换。

## 7. 本轮环境、对账门禁和后续迁移

1. **本轮环境。** 先登记实际生产 pandas/Python/NumPy、时区数据、引擎及选项、环境变量、告警策略和安装制品，再锁 2.3.0 候选。尽管 `v2.3.0.rst:48` 有「Increased minimum version for Python」标题，2.3.0 `pyproject.toml:27–36` 实际声明 Python `>=3.9`，运行时 NumPy 下限按 Python 分别为 `<3.11: 1.22.4`、`3.11: 1.23.2`、`>=3.12: 1.26.0`；不要把构建依赖 `numpy>=2.0`（4–12）当运行时要求。核对实际平台 wheel 和解析出的依赖组合；2.2.2 是首个发布说明称普遍兼容 NumPy 2.0 的版本（含当时 NumPy `StringDtype` 构造限制），2.2.3 是首个称普遍兼容 Python 3.13 的版本，并有 NumPy 2.1 小修（`v2.2.2.rst:13–23`、`v2.2.3.rst:13–30`）。这些是历史兼容节点，不是要求本轮同时升 Python/NumPy。Excel writer 的声明下限见 2.3.0 `pyproject.toml:63–73`（`openpyxl>=3.1.0`、`xlsxwriter>=3.0.5`）。
2. **本轮无 Arrow。** PyArrow 是可选 extra（`>=10.0.1`），不是 2.3.0 基础依赖；2.2.0 缺 Arrow 的导入 `DeprecationWarning` 已在 2.2.1 移除，不要把为它准备的豁免带进 2.3.0。仍按生产告警策略验启动及完整 I/O。生产候选保持 `future.infer_string=False`、CoW 默认关闭并核对环境覆盖，不选 Arrow CSV 引擎、Arrow dtype 后端或强制 Arrow 字符串。引擎、dtype 后端、字符串推断是三个独立选择。依据：`v2.2.1.rst:14–16,72–79`；2.3.0 `pyproject.toml:27–36,63–73`、`pandas/__init__.py:8–22,196–206`、`pandas/core/config_init.py:469–486,512–532,922–930`。
3. **回归与回滚。** 用同一冻结输入、渠道字典和财务规则运行真实现网基线和 2.3.0 候选；准备手算黄金夹具及获准可重放的代表性历史批次。按稳定记录键比较客户号文本和缺失掩码、UTC 瞬间、上海月、渠道桶、Decimal 值和标度、异常归属和原因；校验逻辑输入记录 = 入账记录 + 隔离记录，多条错误理由不重复计单。按月×地区×币种×渠道比较键集合、订单数、有效金额数、精确小计、报表顺序；各级金额独立重算，不能以总额相同或浮点容差掩盖账本差异。再按第 6 节验 Excel。保存环境、夹具版本、差异清单与告警；旧行为确有业务错误的，单列经财务批准的口径修正。未解释的逐笔或分组差异、不可追查的丢行、Excel 重算失败，任一项都阻断切换。先旁路生成并核对，保留旧环境、输入和产物以便回退。
4. **后续迁移，不与本轮捆绑。** 按未来默认 CoW、专用字符串推断及 `observed` 变化预演，清理链式赋值、`include_groups=True`、隐式分组默认和自动降型依赖。2.2.0 曾宣布 3.0 拟把 Arrow 设为硬依赖，2.2.1 已说明重新考虑；不要据旧公告为未来设安装门槛。**2.3.0 源码已可无 Arrow 预演：** 在 `mode.string_storage='auto'` 下，`future.infer_string=True` 推断的专用 `str` 使用 `np.nan` 语义，无 Arrow 时走 Python 后备，有受支持 Arrow 时可走 Arrow；这不同于显式 `string[python]` 的 `pd.NA` 语义。不要用已弃用的 `pyarrow_numpy` 存储名预演；它在 2.3.0 dtype 构造中弃用，在全局存储选项中不接受。用无 Arrow 的隔离任务先验推断列和索引、dtype 判定、缺失掩码、字符串谓词、比较、拼接/连接、空索引和导出；仅在计划采用 Arrow 时再建立有 Arrow 的对照，验平台轮子、性能、依赖体积与回滚。`str.contains`、`startswith`、`endswith` 若显式传非布尔 `na`，按业务规定缺失筛选语义并测布尔掩码。真正迁移时重查目标正式包，不能用 2.3.0 预演替代。依据：`v2.2.0.rst:13–93`、`v2.2.1.rst:72–79`；2.3.0 `pandas/core/dtypes/cast.py:801–804`、`pandas/core/arrays/string_.py:124–190,259–297`、`pandas/core/config_init.py:512–532,922–930`；`v2.3.0.rst:46–74`。
