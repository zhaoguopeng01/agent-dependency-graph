# 月度订单对账｜pandas 2.3.0 正式版值班交接

**建议升级到 2.3.0 时继续使用无 PyArrow 的生产环境，保留现有 C/Python CSV 引擎与 Decimal 账本。** 本轮优先处理三件事：修正筛选回写，明确分组 UDF 的输入，以及验证 Excel 金额单元格和 `SUM`。**不要因 2.3.0 发布说明称已修复 Decimal 写 Excel，就撤掉现有数值导出方案：该说明与所附 2.3.0 源包的写出路径不一致。** 本交接基于发行档案、源码和上游测试文本；未运行脚本、部署或取得实际业务数据。

**引文约定：**未另标版本的文件均来自 **2.3.0 正式源包**。`N230`、`N223`、`N222`、`N221`、`N220`、`N210` 分别指对应版本的 `doc/source/whatsnew/v2.3.0.rst`、`v2.2.3.rst`、`v2.2.2.rst`、`v2.2.1.rst`、`v2.2.0.rst`、`v2.1.0.rst`。「原文」指可回查的上游资料；「建议」是拟采用的做法；「待测」不是已取得的结果。

## 1. CSV：保留文本入口，坏行必须能追到源文件

- **原文：**`read_csv` 支持逐列指定 `dtype`；同列的 `converters` 取代 dtype 转换。`keep_default_na=False` 时只采用显式 `na_values`（没传则不按默认词表认缺失）；`na_filter=False` 会忽略这两项。`on_bad_lines='warn'` 会警告并跳过坏行，不会把该记录交给下游；Python 引擎的回调接收拆分后的字段，C 引擎不支持这种回调，Arrow 的回调契约不同。2.2.0 起相关坏行消息改发 `ParserWarning`，不要只抓 stderr。依据：`pandas/io/parsers/readers.py:173–197,215–244,376–400,2244–2258`；`N220:859–865`。
- **建议：**沿用已验过的 C 或 Python 引擎，锁定地区配置（编码、分隔符、引号、表头、空行与跳行策略）。客户号、渠道、交易时间、金额显式按文本读入，例如 `string[python]`。先保留原始字段，再按列识别空串、纯空白和字面 `NA`／`NULL`；不要全表替换。`000123` 与 `123` 不合并；空客户号不变成 `0` 或字符串 `'nan'`，也不因此丢单。读后再转字符串不能恢复已丢的前导零。各地区及各分块在拼接前统一关键列的类型。
- **建议／待测：**结构损坏默认阻断该源文件或批次；只有原记录能落入隔离台账时才允许跳过。台账保留文件标识及校验值、地区、逻辑记录号或可核对的源行跨度、原字段、失败阶段和原因码。DataFrame 索引不是源行号；引号内换行、跳行及分块都要测。分别放入多列、少列、空白行、坏引号、错表头及列数正确但字段无效的例子，不能指望 `on_bad_lines` 全覆盖。若使用 Python 引擎的 `chunksize` 配 `skiprows`（含 callable），逐记录验证覆盖；若批量读入很大，也要测峰值与连续批次内存。历史依据：`N220:859–865` 的跳行修复，`N221:20–25` 的 CSV 内存泄漏修复，`N210:513–515` 的空/全缺失拼接 dtype 弃用。

## 2. 时间：统一的是瞬时，切分的是上海日历月

- **原文：**2.3.0 对混合偏移字符串未传 `utc=True` 的情形仍文档化了 object 回退和 `FutureWarning`；不能当作本版已普遍禁止，也不能依赖它稳定返回可用的 datetime dtype。`utc=True` 会把有偏移值转换到 UTC，却把无时区值**当作 UTC**；`errors='coerce'` 会把解析失败转为 `NaT`。CSV `parse_dates` 遇不可解析值或混合时区可回退为 object。依据：`pandas/core/tools/datetimes.py:704–710,731–773,940–1012`；`pandas/io/parsers/readers.py:247–305`。
- **建议：**先检查偏移是否存在且符合来源契约，再用 `pd.to_datetime(..., utc=True, errors='coerce', format=...)`。统一写法用明确格式；合规 ISO 8601 有多种写法才考虑 `format='ISO8601'`，不要默认逐元素猜测。缺值、无偏移、非法值和超界分开记录，`NaT` 明确隔离，不靠 groupby 将其滤掉。若财务批准某来源不带偏移，须指定来源时区并另订歧义及不存在时刻的处理。保留原文和 UTC 瞬时，月键用 `utc_ts.dt.tz_convert('Asia/Shanghai').dt.tz_localize(None).dt.to_period('M')`；只在派生列去时区。依据：`pandas/core/arrays/datetimes.py` 的 `tz_convert`（849 起）、`tz_localize`（926 起）、`to_period`（1178 起）。
- **待测：**`2024-01-31T15:59:59Z` 属上海一月；`2024-01-31T16:00:00Z` 属二月，且与 `2024-02-01T01:00:00+09:00` 为同一瞬时。另测闰日、跨年、非法偏移、无偏移和超界。若仍用 `resample`／`Grouper`，核对 `closed`、`label` 和月界：月末**偏移**旧 `M` 迁到 `ME`，不要修改 `to_period('M')` 的月**周期**频率；用 `MS` 则回归月初分箱。旧多列合并 `parse_dates`／`keep_date_col` 改为读后显式组合；不靠 `errors='ignore'`。若另有数字纪元文本配 `unit`，加测精度；这不是偏移字符串路线。依据：`N220:580–588,702–706,898–901`；`pandas/io/parsers/readers.py:955–974`；`N222:29–34`。

## 3. Decimal 和渠道：事实汇总与报表补齐分开

- **金额建议：**沿用「原文本 → 地区规则校验、清洗 → `Decimal(规范字符串)` → Decimal 聚合」。按来源校验小数点、千分位、币符、负号/括号；歧义不猜，拦截非法和非有限值，区分真零与空金额。按币种核算，固定小数位规则、运算上下文、舍入模式和时点（逐笔或合计）；不要先过 `float`，也不要用 `to_numeric` 代替精确解析。金额列可继续用 object 承载 Decimal，聚合只选金额列并验输出类型。`to_numeric` 默认是整数/浮点路线；2.3.0 的字符串 `sum` 和 object `round` 变化不是 Decimal 金额聚合的精度保证。依据：`pandas/core/tools/numeric.py` 的 `to_numeric` 文档（49–78）；`N230:29–31,82–93`；`pandas/core/groupby/groupby.py:3125–3153`。
- **渠道原文：**2.3.0 的分类分组仍默认 `observed=False`，该默认已弃用，将改为 `True`；`dropna=True` 是另一个默认，排除缺失键。`observed=False, dropna=False` 可作为现有分类聚合的显式基线，不代表每个空组合都会调用 UDF。`GroupBy.sum` 默认 `min_count=0`，且分类结果有重索引填零路径；不能只靠 `min_count=1` 推断所有组合的缺失行为。依据：`pandas/core/groupby/groupby.py:1300–1350,3125–3153`；`pandas/tests/groupby/test_groupby_dropna.py` 的 `test_categorical_reducers`、`test_categorical_agg`（506–569、675–685）。
- **渠道建议：**锁定渠道字典、版本和展示顺序。先查字典外值、再转分类；未知代码走单独异常，不得混成真正未填。「未填渠道」是有效订单的独立桶：可显式 `dropna=False`，或在派生键中用经冲突检查的保留标签。推荐先按实际事实汇总（分类键可显式 `observed=True, dropna=False`），再按经财务批准的月份 × 渠道 × 必要地区/币种范围补网格。这样整个无单月也能出现，而不靠 UDF 补空组。未填桶在无单月份是否显示，由财务确认。订单数用 `size`，不要用客户号或金额 `count`；有效金额另计。只给确认无订单的格补 Decimal 零；有单但金额全缺失须另标，不做全表 `fillna(0)`。金额异常订单是否计入订单数由财务定口径，并单独列明未入账金额的原因。
- **待测：**放入有单渠道、未填渠道、零订单渠道、未知代码、有单但金额全空、真实零、负数及整月无单。多地区、币种、多键及空/全空分块都应验订单数、有效金额数、异常数、精确金额、行数和顺序。若 UDF 用 `first`／`last` 或 `idxmin`／`idxmax` 选代表订单，测缺失、并列及空分类；不能将逐列取首个非空值当成取同一笔订单。2.2.1 增加 `first`／`last` 的 `skipna` 并修复 `idxmin`／`idxmax` 缺失和极值路径（`N221:30–31,81–82`）；2.3.0 的分类测试对部分空组 `idxmin`／`idxmax` 预期报错（上述测试 537–545）。

## 4. 老脚本：回写和 UDF 本轮就改

- **筛选回写｜原文／建议：**2.3.0 的 Copy-on-Write（CoW）默认仍为 `False`，可被 `PANDAS_COPY_ON_WRITE` 覆盖。旧语义下先筛行再写列不可靠，先取列再按掩码写的某些旧路径可能改到原表；开启 CoW 后不能靠链式赋值回写。用 `df.loc[mask, col] = values` 直接写原表；`df[col].fillna(..., inplace=True)` 改为整列赋回或在目标 DataFrame 上明确操作。确实要独立子表则用 `.loc[...].copy()` 并明确返回。测试哪些记录更新、未选行不变、Series 右值索引对齐及目标 dtype；检查共享的 `to_numpy()` 视图可能只读，需改数组则明确复制。`"warn"` 用于盘点，不代替 `True` 下验证。依据：`pandas/core/config_init.py:469–503`；`doc/source/user_guide/copy_on_write.rst:55–99` 及其 Chained Assignment 节；`N220:516–577`。
- **分组计算｜原文／建议：**`DataFrameGroupBy.apply` 在 2.3.0 仍默认为 `include_groups=True`；当旧路径实际包含分组列而触发弃用提示时，警告从 `DeprecationWarning` 升为 **`FutureWarning`**，对警告当错误的任务可能构成升级阻断。旧路径遇 `TypeError` 可剔除键列重试；`include_groups=False` 直接用排除分组列的输入。先检查 UDF 是否读键、是否误把数值键加进口径，以及是否修改传入组，再显式选业务列，必要时通过 `(key, group)` 迭代取键。标量汇总优先 `agg`，逐行对齐优先 `transform`，仅任意形状保留无副作用 `apply`。`group_keys` 管结果索引，不是输入列开关；另验 `as_index`、排序、索引、空组及实际返回形状。分组后 `resample` 也审查 `include_groups`；若要兼容 2.1.x，不在那里传 2.2.0 新增的参数，改显式选列或迭代。依据：`N230:70–74`；`N220:691,703–704`；`pandas/core/groupby/groupby.py:175–205,1785–1848,3615–3644`。
- **条件性检查：**若旧清洗依赖 `replace`、`fillna`、`where` 等隐式降型，声明目标类型，另开 `future.no_silent_downcasting` 做迁移回归；不要对客户号和 Decimal 列全局推断。分类字典变更用显式映射或分类重命名。若 UDF 依赖 `SeriesGroupBy.agg` 的 `group.name` 或 callable 被隐式替换成 pandas reducer，也单独测，不顺手改金额口径。依据：`N220:622–647,712`；`pandas/core/config_init.py:932` 起的 `no_silent_downcasting` 注册；`N210:537–540,583–584`。

## 5. Excel：本轮必须核实发布说明与实际制品的差异

**原文与源码对照：**`N230:102–104`（GH#49598）写明修复 Decimal 被存成字符串的问题；但所附 **2.3.0 正式源码**中，`ExcelFormatter._format_value` 对有限 Decimal 没有数值转换；写入前 `ExcelWriter._value_with_fmt` 无 Decimal 分支，有限 Decimal 会落到 `str(val)`。`is_float` 只认 Python/NumPy 浮点，整数判断也不含 Decimal。openpyxl 与 XlsxWriter 都调用这个转换。对比 2.2.3，四个相关 pandas 文件内容相同。依据：`pandas/io/formats/excel.py:596–612,890`；`pandas/io/excel/_base.py:1293–1329`；`pandas/_libs/lib.pyx:1089–1105`、`pandas/_libs/tslibs/util.pxd:67–84`；`pandas/io/excel/_openpyxl.py:486–492`、`pandas/io/excel/_xlsxwriter.py:261–284`；以上两个 writer、`_base.py` 及 `formats/excel.py` 的 2.2.3→2.3.0 文件对比。**这是源码路径判断，不是实际工作簿实测。** 格式代码和 `float_format` 不能把这条路径产生的文本变成可求和的数值；引擎选项可能影响最终单元格，不能据此假定生产行为。

**建议：**保留精确 Decimal 权威账本和可审计的规范金额文本；在导出副本保留独立数值列供财务求和，不在账本中改用 float。主币单位可经范围/精度检查后转换；或由财务批准用最小货币单位整数并清楚标注单位，同时检查单笔和最大合计范围。超界不得静默降精度。锁定实际 writer 及选项；不要靠全局数字字符串自动转换，以免把 `000123` 写成 `123`。带时区 datetime 会被 formatter 拒绝；展示上海日期/时间时先转上海再去时区并标注，或用带偏移文本。依据同上；`to_excel` 除 writer 外建议用关键字参数（`N220:672–675`）。

**放行前待测：**用拟投产的 2.3.0 制品、writer、选项和模板，做一个直接写有限 Decimal 的最小夹具，以及一个正式导出副本；看单元格类型或工作簿 XML，不以显示或 `read_excel` 推断为准。有意测试 `000123`、空号、真零、负数、空金额、最大值和最大合计。让财务实际使用的 Excel 重算 `SUM`，抽检 `COUNT` 及公式范围，与 Decimal 权威结果按预先批准的展示精度对照；公式缓存不是重算证据。出现文本漏加、客户号受损、数值越界或差异超限，即不放行。即使制品确认能把 Decimal 写成数值，也只证明可求和，不证明 Excel 能承载账本的全部精度。

## 6. 回归与放行：按记录、按格、按工作簿三层核对

1. **建基线。**盘点实际旧 pandas、Python/NumPy、时区数据、CSV/Excel 引擎与选项、环境变量、字典、清洗规则、UDF 和 warnings 策略，不把档案的 2.2.0 当作已知生产版。冻结同一份经授权的代表样本及人工可算的合成边界样本；比较「旧环境＋旧脚本」「2.3.0＋旧脚本（能跑则跑，失败也记）」「2.3.0＋改后脚本」。若实际更换 NumPy/Python，尽量做独立对照。发行或补丁修复仅在命中路径时纳入差异解释，不预先假定影响业务。
2. **按记录比。**核对文件清单和逻辑记录覆盖，用稳定源身份比较接收/隔离、原值、原因码、UTC 瞬时、上海月键、渠道桶和 Decimal；含多个异常的记录按身份去重做行数守恒。缺客户号的有效单、缺渠道的有效单必须可追到输出或明确批准的处置。测试不依赖 pandas 内部哈希作跨版本身份（`N220:507–508`）。
3. **按格比。**按月、地区、渠道、币种逐格断言订单数、有效金额数、异常数及 Decimal 精确金额，再查总计、补齐行、排序、索引、dtype 与分类字典。以独立 Decimal 计算或人工期望作第二基准，不能只比较总额、用浮点容差比较账本，或把旧结果当唯一真值。任何修正旧漏计造成的差异都列受影响记录、金额和口径，由财务签核。Excel 单独按第 5 节判定。
4. **放行。**在无 Arrow 的实际部署镜像和 warnings 策略下做启动、整批重跑及连续批次验证；先影子出表，不覆盖正式账。未解释差异、异常链断裂、`SUM` 未验或换页/公式范围漏算均阻断。保留可回滚旧制品、锁文件、输入清单、字典/规则版本和对应输出，便于按同一批输入重跑。

## 7. 环境准备：本期与后续迁移是两件事

**本期 2.3.0｜原文：**`pyproject.toml:28–36,63–73` 声明 Python ≥3.9，NumPy 下限按 Python 分别是 ≥1.22.4（<3.11）、≥1.23.2（3.11）、≥1.26.0（≥3.12），没有旧版的 `<2` 上限；不要用 `N230` 中夹在字符串比较段落里的 Python 小标题替代包元数据。还声明 dateutil、pytz、tzdata；所选 Excel writer 的下限为 openpyxl 3.1.0 或 XlsxWriter 3.0.5。PyArrow ≥10.0.1 是可选项，不是本期核心依赖。2.2.0 无 Arrow 导入时的弃用警告在 **2.2.1 已移除**，2.3.0 的导入路径没有该警告；不要沿用“无 Arrow 可能因此启动失败”的旧判断。另有 `PANDAS_DATA_MANAGER` 环境变量警告，要独立检查。依据：`pandas/compat/_optional.py:35–53`；`pandas/__init__.py:8–35,196–206`；`N221:14–16,72–79`；旧警告见 `2.2.0/pandas/__init__.py:206–231`。

**本期建议／待测：**锁定实际可安装的轮子、平台、Python/NumPy、时区数据及 writer；不要把最低依赖宣称当成所有组合均已验证。能保持现有兼容 Python/NumPy 就不要同时切换；若必须切换，2.2.2 是首个普遍兼容 NumPy 2.0 的系列补丁，2.2.3 增加 Python 3.13 兼容并修正 NumPy 2.1 小问题，2.3.0 更新 NumPy ≥2 的 `__array__` `copy` 语义；测自定义计算与数组互转的实际路径。NumPy 的 `StringDType` 不是 pandas 的 `StringDtype`。本期显式维持 `future.infer_string=False`，锁定生产 CoW 策略，检查 `PANDAS_FUTURE_INFER_STRING` 和 `PANDAS_COPY_ON_WRITE`。依据：`N222:15–23`；`N223:15–30`；`N230:20–25`；`pandas/core/config_init.py:469–486,922–930`。

**后续迁移｜字符串与 CoW 分开试。**2.2.0 发布说明当时提出 3.0 硬依赖 PyArrow，2.2.1 已明确重新考虑；**不能把旧计划当作 3.0 安装要求**。2.3.0 已可在无 Arrow 的环境用 `future.infer_string=True` 试验新字符串推断：`mode.string_storage='auto'` 下推断使用带 `np.nan` 语义的 pandas `StringDtype`，有受支持 Arrow 则用 Arrow 存储，否则回退 Python。强制 `storage='pyarrow'` 不会这样回退；显式 `string[python]` 或通常的 `dtype='string'` 仍是 `pd.NA` 语义，不等同推断出来的 `str`。`string[pyarrow_numpy]` 已弃用；确需指定 Arrow＋NaN 时用 `pd.StringDtype(storage='pyarrow', na_value=np.nan)`，随推断模式可用 `"str"`。依据：`N220:15–93`；`N221:72–79`；`N230:70–74`；`pandas/core/config_init.py:506–532,922–930`；`pandas/core/arrays/string_.py:139–190,259–298`；`pandas/core/dtypes/cast.py:801–804`。

**后续待测与迁移门槛：**在 2.3.0 先跑 CoW `True`，另跑无 Arrow 的推断试验；如拟采用 Arrow，再跑有 Arrow 的推断及最后的组合。核对 `isna()`、相等/不等及筛选掩码、`.str` 方法（需要时明确 `na=False`）、非字符串回填、缺失/全空、跨块拼接与连接、列名/索引和空索引集合运算；不以 `dtype == object`、缺失哨兵身份或单一布尔掩码 dtype 判断业务含义。2.3.0 的混合字符串比较、启用推断后的空索引集合运算、`replace` 返回 dtype 及字符串归约均有变动；不要对全文本列运行宽泛 `sum` 当金额。依据：`N230:26–31,43–74,87–100`；`pandas/tests/io/parser/dtypes/test_dtypes_basic.py:546–584`；CoW 默认迁移见 `doc/source/user_guide/copy_on_write.rst:9–22,55–83`。迁到实际 3.x 前重新核对目标版依赖、默认值和已移除接口，并重跑上述放行矩阵。

**Arrow 选择不要绑在一起。**默认字符串推断、`dtype_backend='pyarrow'` 的结果存储、`engine='pyarrow'` 的 CSV 解析是不同开关。以后即使装 Arrow，也可保留 C/Python 读 CSV。若另评估 Arrow CSV，2.3.0 包装器先调用 Arrow 读表，再做 pandas dtype 转换；不能假定传 `dtype` 就能阻止解析阶段吞掉前导零。单测前导零和空号、`converters`／`chunksize`／`thousands` 等不支持项、坏行契约和 CSV 方言。若另议 Arrow Decimal，分项目验 precision/scale、溢出、空值、聚合和导出；本轮不变更。依据：`pandas/io/parsers/readers.py:376–400,428–437,485–503`；`pandas/io/parsers/arrow_parser_wrapper.py` 的解析选项设置、`_finalize_pandas_output`（191–211 的 `astype`）及 `read`（261 起的 `pyarrow_csv.read_csv`）。
