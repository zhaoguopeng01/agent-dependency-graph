# 月度订单对账：pandas 2.2.0 正式版升级交接

**结论：建议先在不装 PyArrow 的环境里评估并锁定 2.2.0，保持现有 CSV 和 Excel 引擎，把业务口径显式化。** 不把换引擎、启用未来字符串推断或全面启用 Copy-on-Write（CoW）混进本次生产升级。放行以逐笔归月、分组计数、Decimal 金额、异常台账和 Excel 实际求和全部通过为准，不以总金额相同为准。本交接是发行档案和源码评估，未运行脚本、未部署、未取得业务数据；实际生产基线版本和脚本调用点待确认。下文区分「原文」「建议」「待验」，引用均为发行源包内路径，函数或小节名可直接定位。

## 1. CSV、客户号与异常追查：沿用文本入口，固定缺失规则

- **原文：** `read_csv` 可按列指定 `dtype`；同一列有 `converters` 时，转换器替代 dtype 转换。`keep_default_na=False` 配合按列 `na_values` 只识别指定标记；`na_filter=False` 会使这两项失效。`on_bad_lines` 主要处理字段过多的记录，不是所有坏数据的校验器。依据：2.2.0 `pandas/io/parsers/readers.py`，`read_csv` 参数文档 `dtype`、`converters`、`na_values`/`na_filter`（222–240）、`on_bad_lines`，以及 243–244、327–364、409–424。
- **建议：** 保留已验证的 C 或 Python 引擎和各地区 CSV 方言，客户号、时间、金额、渠道先按文本读取，例如显式 `string[python]`，已验证的显式 `object` 文本路径也可保留。客户号不要先读数字再转字符串；`00123` 与 `123` 不等同，空号也不是 `0`。建议关闭默认 NA 词表，在保留原始字段后按字段规则归一为空值；若在读入时做 NA 转换，须另存可定位的原文。用 `isna()` 判缺失，不靠与 `None`、`NaN` 或 `pd.NA` 作等值比较。不要用 `skip` 或 `warn` 让结构坏行从对账中消失。保留文件标识、地区、稳定的逻辑记录号或原始行范围、原始字段、规则版本和原因；有引号内换行、跳行或分块时，DataFrame 索引不能当物理行号。结构坏行可以让批次失败，或经可审计的预校验隔离；两种策略都要能定位原文。
- **待验：** 各地区的编码、引号、分隔符、空白裁剪规则、空字段与字面 `NA`/`NULL`/`None` 是否有业务区别；覆盖多字段、少字段、坏引号、编码错误、前导零、超长客户号和分块边界。若配置涉及 `delim_whitespace=True`，2.2.0 已弃用，改 `sep=r'\s+'` 前后测引号等边界；若没有此调用，不改 CSV 方言（同文件 401–408）。

## 2. 交易时间：先统一瞬间，再按上海日历切月

- **原文：** 2.1.0 已弃用不带 `utc=True` 的混合时区解析，不能把未来报错当作 2.2.0 已全面生效；CSV 的解析路径在无法表示整列时可返回未转换的 `object`。`to_datetime(..., utc=True)` 将带偏移值转为 UTC，但会把无时区值直接视为 UTC；`errors='coerce'` 会将失败值置为 `NaT`。依据：2.1.0 `doc/source/whatsnew/v2.1.0.rst:466–490`；2.2.0 `pandas/io/parsers/readers.py:245–305`、`doc/source/user_guide/io.rst` 的 `Parsing a CSV with mixed timezones`、`pandas/core/tools/datetimes.py::to_datetime` 的 `utc`、`errors`、`format` 参数。
- **建议：** 保留原文，先校验偏移存在，再按每种来源的明确格式调用 `pd.to_datetime(..., utc=True, errors='coerce')`；格式确属 ISO 8601 才用 `format='ISO8601'`，不要用 `format='mixed'` 掩盖日月歧义。区分真正缺失、缺偏移、格式错误和越界；`NaT` 要入台账，不可在分组时静默消失。有效行走 `utc_ts.dt.tz_convert('Asia/Shanghai')`，从上海时间取年月；用月 Period 时，可先 `.dt.tz_localize(None)` 保留上海墙钟，再 `.dt.to_period('M')`，UTC 原列保留。沿用正确的上海归月口径；若老脚本用 `resample('M')` 或 `Grouper(freq='M')` 表示月末**偏移**，2.2.0 应改 `ME` 并核对 `closed`、`label`，不要把表示自然月的 Period `'M'` 一并替换。依据另见 2.2.0 `doc/source/whatsnew/v2.2.0.rst:580–620`、`pandas/core/arrays/datetimes.py::DatetimeArray.to_period` 和 `tz_localize`。
- **待验：** 用 `2024-01-31T15:59:59Z` 与 `2024-01-31T16:00:00Z` 分别断言上海 1 月和 2 月；再测不同偏移表示同一瞬间、源地月份不同于上海、年末、闰日、非法日期和无偏移。业务若允许无偏移，须先确认来源时区及夏令时歧义策略，不能默认 UTC 或上海。

## 3. 金额：沿用 Decimal，不把读入或导出的数字表示当账本

- **原文：** CSV `decimal` 只是小数点字符，`thousands` 是千分位字符，`float_precision` 是 C 引擎的浮点转换选项，都不是 Decimal 类型契约。源包有文本映射到 Decimal 和含 Decimal 的分组用例，不能据此推断任意聚合或导出都保持类型与精度。依据：2.2.0 `pandas/io/parsers/readers.py:327–330,420–424`、`pandas/tests/series/methods/test_map.py::test_map_decimal`、`pandas/tests/groupby/test_groupby.py:3325–3350`。
- **建议：** 按来源验证货币符号、分隔、负数和小数位，清洗后用 `Decimal(规范文本)`，不要经过 `float`、`to_numeric` 或 `Decimal(float)`。拒绝非有限值，区分缺失、无效、真实零，锁定币种、标度、Decimal 上下文精度、舍入方式与舍入时点；不跨币种直接加。保留已验证的纯 Decimal 计算，以独立的 Decimal 求和验证分组结果，显式断言标量类型和缺失语义。不把全缺失组当零，不把无订单渠道的展示零回填到订单明细。
- **待验：** 查 `fillna`、`replace`、`where`、`mask` 等是否依赖 object 结果自动降型：2.2.0 弃用该行为；建议用明确类型契约，`future.no_silent_downcasting=True` 放单独回归，`infer_objects(copy=False)` 仅在确实需要旧推断时考虑。检查 UDF 若用 nullable 整数 `.to_numpy()`，2.2.0 默认转换已变，例如含缺失的 nullable 整数可变成浮点，不可把精度保证寄托在该桥接上。依据：2.2.0 `doc/source/whatsnew/v2.2.0.rst:622` 起 `Deprecated automatic downcasting` 小节、213–244。

## 4. 渠道骨架与按组计算：分别处理空渠道、未知渠道和未观测渠道

- **原文：** 分类键 `observed=False` 可列出未观测类别，多键时可能扩展为组合；`dropna=False` 保留缺失键，默认会丢掉。2.1.0 弃用的是 `groupby` 的 `observed=False` **默认值**，不是禁用显式 `False`；2.2.0 也开始弃用 `pivot_table` 的同一默认值。2.2.0 源包还有对分类键 `observed` 与 `dropna` 的组合测试，但不是业务多键、自定义归约、透视或排序的验收。依据：2.1.0 `doc/source/whatsnew/v2.1.0.rst:537`；2.2.0 `doc/source/user_guide/groupby.rst:1313–1372`、`pandas/tests/groupby/test_categorical.py::test_groupby_categorical_dropna`（1891 起）、`doc/source/whatsnew/v2.2.0.rst:714`，分类构造另见 `pandas/core/arrays/categorical.py::Categorical`。
- **建议：** 字典继续作唯一渠道顺序来源，先校验非空值是否在字典内，再转 `CategoricalDtype`；否则未知值变缺失后会混进未填写桶。未知值单列异常或走财务批准的独立桶。可保留显式 `groupby(..., observed=False, dropna=False)`，且要用实际汇总形态验证。更可控的做法是先以 `observed=True, dropna=False` 汇总实际订单，再按指定月份、地区与完整渠道字典补骨架，单独并回未填写桶；也可在分组前用不会冲突的业务标签表示未填写。选择一条固定路径，不依赖默认参数或碰巧的排序。用 `size` 或等价行数统计订单，不用客户号或渠道的 `count`；空渠道、无订单渠道、真实净额为零、全缺失金额应能区分。完全无订单的月份是否也要出表，取决于明确提供的月份骨架，不能由分类键凭空生成。
- **原文与建议：** 2.2.0 `DataFrameGroupBy.apply` 的 `include_groups` 默认仍为 `True`，默认路径会尝试包含数据中的分组列，遇 `TypeError` 可排除分组列重试；包含分组列的计算已弃用，相关 `resample` 路径也要盘点。这与 `group_keys`（输出索引是否带组键）不是一回事。优先把归约、逐行同形计算改为等价的列选择加 `agg`、`transform`，保留确需 `apply` 的纯函数并用 `include_groups=False`；需要键时从 `g.name` 或显式键与子表迭代取得，不在 UDF 内修改分组对象，也不依靠回退。若同一脚本必须跑 2.1.x，不能直接把新参数传给旧版；优先用显式选列或 `agg`，否则做独立兼容分支。依据：2.2.0 `pandas/core/groupby/groupby.py::apply`（1785–1848）及其 API 文档、`doc/source/whatsnew/v2.2.0.rst:691`、`doc/source/user_guide/groupby.rst:1239–1245`。
- **待验：** 固定 UDF 输入列、组键和输出索引，比较返回形状、顺序、dtype、行对齐和空组行为。特别测数字分组键过去是否误参与计算、实际空渠道、多地区多月份、未出现渠道、未知值及全缺失金额；不要把旧脚本的误算当黄金结果。

## 5. 筛选回写：升级前明确写原表还是写工作副本

- **原文：** 先筛行再取列赋值不会可靠写回；先取列再筛行的典型写法在旧模式下有时能写回，2.2.0 已开始警告；列切片上 `inplace=True` 也在弃用范围。2.2.0 CoW 默认关闭（可由环境变量覆盖），可用 `"warn"` 盘点行为变化，切到 `True` 时链式赋值不能更新父对象。依据：2.2.0 `doc/source/whatsnew/v2.2.0.rst:20–45,516–577`、`pandas/core/config_init.py:466–483`、`doc/source/user_guide/copy_on_write.rst` 的 migration guide 和 Chained Assignment 小节。
- **建议／待验：** 写原表用 `df.loc[mask, 'col'] = values`；独立工作集用 `df.loc[mask].copy()`，如需回写再按稳定键对齐；列级 `inplace` 改整表方法或显式赋回。对每条路径断言原表哪些记录被改、哪些不改，检查重复索引、布尔掩码和 RHS 对齐；若 UDF 经 NumPy 改数组，也检查 CoW 下共享数组的只读限制。分别跑默认模式、`"warn"` 诊断与 CoW `True`，不以清除所有广泛诊断警告为目标，也不靠关闭警告放行。

## 6. Excel：2.2.0 的关键是数值单元格，不是显示格式

- **原文：** 2.2.0 的 `ExcelWriter._value_with_fmt` 识别整型、浮点、布尔和日期等；Python `Decimal` 不走这些数值分支，落到 `str`。常用 `openpyxl` 和 `xlsxwriter` 写入路径都调用它。因此默认路径下直接传 Decimal 不能保证财务 `SUM` 计入；金额看起来像数字、套数字格式或 `read_excel` 自动推断为数值，均不足以证明原单元格是数值。Calamine 是新增**读取**引擎，不修写入；`ExcelFormatter._format_value` 还拒绝带时区的日期值。依据：2.2.0 `pandas/io/excel/_base.py::ExcelWriter._value_with_fmt`（1293 起）、`pandas/io/excel/_openpyxl.py:490`、`pandas/io/excel/_xlsxwriter.py::_write_cells`（262 起）、`pandas/io/formats/excel.py::_format_value`（596 起）、`doc/source/whatsnew/v2.2.0.rst:309–327`。
- **建议：** 锁定 writer 与版本；只在导出副本生成经标度和范围校验的数值列，例如已按财务规则量化后转浮点供展示与求和，或让财务明确使用整数最小货币单位列。前者必须约定精度边界与显示/求和容差，后者也必须验证单笔和汇总不超 Excel 的有效精度，并明确单位。超界或验算失败要阻止当作正常数值表发布。另附权威 Decimal 汇总及精确文本明细或审计文件，Excel 不取代账本。客户号写文本保留前导零；时间如需导出，用明确标注的上海本地无时区时间，或带偏移的原文/ISO 文本。
- **待验：** 用实际 writer 检查单元格类型或工作表 XML，并用财务实际 Excel 客户端重算代表性 `SUM` 区域，对账到约定的货币标度；验证最大金额、大累计值、负数抵消、零、空白、公式引用和客户号。仅由 pandas 回读、读取公式缓存或检查显示截图不算通过。

## 7. 升级门禁与后续迁移

1. **当前 2.2.0：** 先记录现网 pandas/Python/NumPy、时区数据、CSV 和 Excel 引擎版本、配置和警告策略，保存旧环境锁文件及可重放输入。目标 Python ≥3.9，按 Python 版本检查 `pyproject.toml` 中 NumPy 约束及现有 writer 的最低依赖。PyArrow 不是 2.2.0 基础硬依赖；未安装或低于 10.0.1 时，导入路径会发 `DeprecationWarning`，若 CI 或作业将该警告提升成错误，须专门验启动；若批准临时豁免，只限定已知导入告警，不吞业务弃用警告。保持 `future.infer_string=False`、不选 `engine='pyarrow'`、`dtype_backend='pyarrow'` 或 Arrow 字符串存储；CSV 引擎、输出后端和字符串推断是独立选择。另以签名为准：`read_csv` 的 `dtype_backend` 未传时是 `lib.no_default`，不要因参数说明文字而假定默认等同显式 `numpy_nullable`。依据：2.2.0 `pyproject.toml:31–38,72–74`、`pandas/__init__.py:206–231`、`pandas/compat/_optional.py` 的 `VERSIONS`、`pandas/core/config_init.py` 的 `future.infer_string`/`mode.string_storage`、`pandas/io/parsers/readers.py::read_csv` 签名及 `dtype_backend` 参数文档。
2. **回归与放行：** 用同一冻结输入、同一渠道字典和财务规则对比真实现网基线与 2.2.0，不以某个 2.1.x 档案版本替代现网。准备小型手算黄金夹具，以及获准后可重放的代表性历史批次。按稳定记录键比较客户号/缺失掩码、UTC 瞬间、上海月、渠道、Decimal 值与标度、异常归属及理由；按月份×地区×币种×渠道对比分组键集合、订单笔数、有效金额笔数和 Decimal 金额，补验字典顺序、空渠道和无订单渠道。输入逻辑记录应能对上入账与隔离记录（多条错误理由不重复计订单）；逐级金额独立重算，精确比较，不使用浮点容差掩盖账本差异。Excel 另按第 6 节验。使用默认无 Arrow 环境做放行，CoW 与未来选项用隔离运行；保存警告和差异清单。若发现旧结果确有业务错误，单列经财务批准的口径修复与预期差异；未解释的差异不放行。保留旧环境、原输入和旧产物，先旁路生成、核对后再切换，失败可回退。
3. **后续迁移：** 按 **2.2.0 发布时** 的 3.0 计划准备默认 CoW 和专用字符串推断，发布说明当时还计划让 PyArrow 成为必需依赖；这是当时的计划，不是对后来正式版本的保证。单独准备含 Arrow 的环境验证安装、平台轮子、依赖体积和回滚，再用 `future.infer_string=True` 预演字符串列、索引与列名、缺失标记、连接、导出和 dtype 检查；显式 `string[python]` 与未来推断不是同一个测试。继续消除链式赋值、`include_groups=True`、隐式 `observed` 和降型依赖；不要把后续引入 Arrow Decimal、换 CSV 引擎或换 Excel 引擎当作必做项。真正迁移前以届时目标发行包重查默认项、依赖与兼容矩阵。依据：2.2.0 `doc/source/whatsnew/v2.2.0.rst:13–93,516–577,691,714` 及上文各事项源码。
