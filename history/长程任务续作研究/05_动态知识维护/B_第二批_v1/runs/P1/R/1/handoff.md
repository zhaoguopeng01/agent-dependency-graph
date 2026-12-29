# 月度订单对账｜pandas 2.2.0 正式版升级交接

**结论：本轮可以沿用无 PyArrow 的生产路线。** 升级到 2.2.0 时不要同时更换 CSV 引擎、字符串后端或金额表示。优先修正筛选回写和分组 UDF 对隐式行为的依赖；把 Excel 的可求和列与精确账本分开验收。以下是基于发行说明、源码和上游测试的评估，未运行脚本、未部署，也未取得实际业务数据。

**引用约定：**下文源码路径均相对于发行源码包，未另标版本的均为 **2.2.0**。`N22` = `2.2.0/doc/source/whatsnew/v2.2.0.rst`，`N21` = `2.1.0/doc/source/whatsnew/v2.1.0.rst`。文中的「原文」「建议」「待测」分别指上游可证实行为、实施建议和业务验收事项。

## 1. CSV：保留文本入口，把结构坏行与字段错误分开

- **原文：**`read_csv` 支持逐列指定 `dtype`，并要求配合合适的 NA 设置保留文本；同列指定 `converters` 时，转换器取代 `dtype` 转换。`keep_default_na=False` 时只认明确列出的 `na_values`；`na_filter=False` 会让这两个 NA 参数失效。依据：`pandas/io/parsers/readers.py:173–197,215–244`。
- **建议：**沿用已验证的 C 或 Python 引擎，并显式锁定引擎、编码、分隔符、引号、表头等地区配置。客户号、渠道、交易时间、金额按文本读入，例如显式 `string[python]`；需要追查原字段时先用 `keep_default_na=False` 保留标记，再派生规范列。按列决定空字符串、纯空白和字面 `NA`/`NULL` 的意义，不要全表替换。`000123` 与 `123` 不合并，空号不转成 `0` 或字符串 `'nan'`，也不因客户号空就丢掉订单。读完再转字符串无法恢复已丢的前导零。原始文件和原始字段不覆盖；跨地区或分块拼接前统一关键列类型。空文件/全空分块也纳入测试（拼接 dtype 相关弃用见 `N21:513–515`）。
- **原文：**`on_bad_lines='warn'` 是警告后跳过，不是把记录交给下游；2.2.0 将原先写到 stderr 的这类消息改为 Python `ParserWarning`。Python 引擎的回调收到拆分后的字段列表，不是完整原始记录；C 引擎不支持这种回调。2.2.0 新增 Arrow 引擎的 `on_bad_lines`，回调是 Arrow 的 `invalid_row_handler` 接口，不能照搬 Python 回调。依据：`readers.py:374–398,2242–2256`（完整路径见上）、`pandas/io/parsers/arrow_parser_wrapper.py:96–118`、`N22:337,859–865`。
- **建议／待测：**默认让结构错误阻断该批次或源文件；只有异常能落账时才允许跳过后继续。记录文件标识与校验值、地区、逻辑 CSV 记录号或可核对的原始行跨度、失败阶段、原字段和原因码。不能把解析后的 DataFrame 索引当作源行号：引号内换行、跳行、分块都会破坏对应关系。对账要另外验证列数不足、空白行、坏引号、表头错位和列数正确但字段无效的记录，不指望 `on_bad_lines` 全包。收集 Python warnings，不只抓 stderr。若现用 Python 引擎且把 `chunksize` 与 `skiprows`（含 callable）合用，专项比较实际读入记录；2.2.0 修了这两条路径（`N22:861–863`）。

## 2. 时间：先确定瞬时，再按上海日历切月

- **原文：**混合 UTC 偏移的字符串在不指定 `utc=True` 时，可能得到 object 结果并触发弃用警告；不要把 2.2.0 记载的混合类型对象错误修复理解为所有混偏移字符串现在都报错。`utc=True` 将带偏移值转换为 UTC，但会把无时区输入**当作 UTC**；`errors='coerce'` 会把解析失败转为 `NaT`。CSV 的 `parse_dates` 在混时区或有坏值时可能退回 object。依据：`N21:466–501`、`N22:769–770`、`pandas/core/tools/datetimes.py:699–765,947–1005`、`pandas/io/parsers/readers.py:245–305`。
- **建议：**先验证偏移存在且符合地区输入约定，再对合规文本 `pd.to_datetime(..., utc=True, errors='coerce', format=...)`。单一格式用明确格式；合法 ISO 8601 写法不同才用 `format='ISO8601'`，不把逐元素 `mixed` 猜测当默认。无偏移走异常，除非财务明确批准按来源时区解释并处理歧义。分别记录缺值、无偏移、非法值和超界值；不要让 `NaT` 靠分组默认值消失。保留原文本及 UTC 瞬时，派生上海本地时间后再取月，例如 `utc_ts.dt.tz_convert('Asia/Shanghai').dt.tz_localize(None).dt.to_period('M')`；去时区仅用于本地月键或展示，保留权威 UTC 列。依据：`pandas/core/arrays/datetimes.py` 的 `tz_convert`、`tz_localize`、`to_period`（`to_period`:1176–1228，明确提示丢弃时区）。
- **待测：**例如 `2024-01-31T15:59:59Z` 属上海一月，`2024-01-31T16:00:00Z` 属二月，后者与 `2024-02-01T01:00:00+09:00` 应同一瞬时同一月；另测闰日、跨年和错误偏移。若旧脚本用 `resample`/`Grouper` 的月末**偏移**，2.2.0 将 `M` 弃用为 `ME`，不要把 `to_period('M')` 的月周期频率全局替换。若用月初偏移 `MS`，核对 2.2.0 的 MonthBegin 分箱修复，并确认 `closed`、`label` 和月界。若有多列合并 `parse_dates` 或 `keep_date_col`，改为读后显式组合；不用 `errors='ignore'`。依据：`N22:580–588,702–706,898–901`。

## 3. 金额与渠道：精确计算不变，报表覆盖范围显式化

- **金额建议：**沿用「原始文本 → 地区规则清洗 → `Decimal(清洗后字符串)` → Decimal 聚合」。按来源校验小数点、千分位、币符、负号/括号；未知或歧义写法不猜。拦截非法值及非有限 Decimal，区分空金额和真实零。锁定币种或先分币种核对，固定允许小数位、精度上下文、舍入方式和舍入时点（逐笔还是汇总），不在升级中改变。不要走 `float` 再转 Decimal，也不要用 `to_numeric` 代替精确解析；其默认结果是整数或浮点 dtype，`errors='ignore'` 在 2.2.0 已弃用。`Decimal` 值列可继续用 object 承载，不依赖 Arrow decimal 推断。依据：`pandas/core/tools/numeric.py:49–78`、`N22:706`；`N22:896` 和 `pandas/tests/groupby/test_groupby.py` 的 GH#54847 用例仅证明排序时 **Decimal 与 NA 作为分组键**的修复，不保证金额值列任意 UDF 或汇总都正确。
- **分组原文：**分类键的 `observed=False` 在 2.2.0 仍是默认，但自 2.1.0 起已弃用这个默认值；`dropna=True` 是另一项默认，会排除 NA 键。显式 `observed=False, dropna=False` 可作为现有分类分组路线的基线。上游测试覆盖分类缺失及未观察类别的若干聚合和多键情形，不等于每种 UDF 都会为每个空组合运行。依据：`pandas/core/shared_docs.py:148–179`、`N21:537`、`pandas/tests/groupby/test_groupby_dropna.py:506–569,675–685`、`pandas/core/groupby/groupby.py:5546–5630`。
- **报表建议：**固定渠道字典、顺序及版本；**先查非法渠道，再转分类**，避免字典外值和真正未填值混作一类。未填渠道是有效订单的独立桶；若用保留标签，只在派生键上填入，并检查与字典值无冲突。建议把事实汇总与补齐报表分开：先汇总实际订单（显式保留缺失桶），再按财务指定的「月份 × 渠道」（如有地区维度也显式列入）网格补齐合法渠道。这样连整个无订单月份也能列出，且不会依赖 `apply` 生成空组；是否每月都显示零笔的未填桶由财务确认。按订单行用 `size`，不用客户号或金额的 `count` 数订单。用有效金额计数及显式 `min_count`（或经验证的 Decimal reducer）区分「有单但无有效金额」与「无订单」；只对确认无订单的格补 Decimal 零，不全表 `fillna(0)`。2.2.0 `GroupBy.sum` 默认 `min_count=0`，对未观察组合还存在填零的重索引路径，不能仅凭 `min_count=1` 推断所有组合的输出。依据：`pandas/core/groupby/groupby.py:2988–3076,3125–3153,5546–5630`。
- **待测：**同一个月放入有单渠道、未填渠道、零订单渠道、未知代码及有单但金额全空的组合；另加整月无单和多地区场景。验证订单数、有效金额数、异常数、Decimal 类型及金额、网格行数和排序。遇到区别时区分库修复、旧脚本丢单和新实现回归，不能靠总额抵消判定通过。

## 4. 老脚本必须审查的回写与自定义计算

- **回写｜原文与改法：**2.2.0 已开始发出链式赋值弃用警告：先筛行再赋列不能可靠回写；先取列再按掩码写的某些旧路径仍能改原表，但 CoW 下不能。用 `df.loc[mask, col] = values` 直接写目标；`df[col].fillna(..., inplace=True)` 改为显式整列赋回，或在原 DataFrame 上按列调用。若业务要的是独立子表，用 `.loc[...].copy()` 并明确返回子表，不靠别名联动。测试精确更新了哪些源记录、未选行是否不变、右侧 Series 的索引对齐和目标 dtype。2.2.0 的 CoW `"warn"` 模式用于盘点，可能很吵；另用 `True` 真正验证行为，包括共享底层数组时 `to_numpy()` 可能只读的路径。依据：`N22:20–45,516–577,817`、`pandas/core/config_init.py:466–483`、`doc/source/user_guide/copy_on_write.rst:63–99,233–288`。
- **UDF｜原文与改法：**2.2.0 新增 `DataFrameGroupBy.apply(..., include_groups=False)`，分组列不传给 UDF；当前默认 `True` 的行为已弃用，且旧路径遇 `TypeError` 时可能剔除分组列重试。分组后的 `resample` 也有这项弃用。不要只加开关消警：先查 UDF 是否读取键列、是否因数字键参与计算而变值、是否原地修改传入的组。用明确的业务列；需要键时可显式迭代 `(key, group)`。标量汇总优先 `agg`，逐行对齐优先 `transform`，确需任意形状才保留无副作用 `apply`。显式验收 `group_keys`、`as_index`、排序、索引及空组，`group_keys` 并不控制传入 UDF 的列。若同一份脚本也须在 2.1.x 跑，不要在那里传 2.2.0 才有的 `include_groups`；可先显式选业务列或用分组迭代。依据：`pandas/core/groupby/groupby.py:175–205,1785–1853,3595–3625`、`pandas/tests/groupby/test_apply.py:1552–1565`、`pandas/core/shared_docs.py:148–179`、`N22:691,703–704`。若用 `SeriesGroupBy.agg` 的 `group.name` 或依赖 `sum`/`np.sum` 被 pandas 隐式替换，也应单独核对语义（`N21:537–540,583–584`）。
- **dtype 待核：**若清洗靠 `replace`、`fillna`、`where` 等方法之后恰好降型，改为明确的目标 dtype；确需复制旧推断才评估显式 `infer_objects`。可单独开启 `future.no_silent_downcasting` 验证未来行为。尤其不要给客户号列或 Decimal 列做全局推断。若通过 `replace` 改分类字典，改用明确的映射或分类重命名。依据：`N22:622–647,712,817`。

## 5. Excel：`SUM` 可用与账本精确是两个验收项

**原文：**在 2.2.0 的 pandas 写出路径中，有限 `Decimal` 到 `ExcelWriter._value_with_fmt` 会落到 `str(val)`；openpyxl 和 XlsxWriter 都调用这个转换，不能把直接 `to_excel` 的 Decimal 或设置数值显示格式当成数值单元格。`float_format` 是浮点处理，不会把 Decimal 文本变数值。带时区 datetime 会在格式化时被拒绝。依据：`pandas/io/excel/_base.py:1293–1329`、`pandas/io/excel/_openpyxl.py:442–491`、`pandas/io/excel/_xlsxwriter.py:241–284`、`pandas/io/formats/excel.py:596–612`。2.2.0 新增 calamine 是**读取**功能，不是写出方案（`N22:307–324`）。

**建议：**锁定实际写入引擎及版本；保留精确 Decimal 账本和可审计的规范金额文本，另在导出副本中提供经过范围检查和财务批准的数值列。可用受控转换的主币单位数值，或让财务同意用最小货币单位整数求和；后者也要检查单元格值和最大合计的精度范围，超界不得静默转换。展示上海时间时先转上海再去时区并标明含义，或导出含偏移的时间文本。客户号保留文本，避免写入选项将数字形文本自动转数值；空号保持约定的空白。`to_excel` 除 writer 外改用关键字参数（`N22:672–675`）。

**待测：**检查实际工作簿的单元格类型，不只看显示或 `read_excel` 的自动推断。用财务实际使用的 Excel 重算 `SUM` 和抽检 `COUNT`，对照 Decimal 权威结果及事先批准的展示精度；测试最大金额、最大汇总、负数、真零、空值及 `000123`。读到公式或缓存值不代表已经重算。数值列偏差超限或有文本漏加即不通过。

## 6. 回归、放行与下一阶段准备

1. **先建对照。**盘点实际旧版、Python/NumPy、CSV 与 Excel 引擎、选项/环境变量、时区数据、渠道字典和实际 UDF；不要把档案中最近的 2.1.4 当成已知生产基线。冻结同一份经授权的代表样本及人工可算的合成边界样本。比较「旧环境+旧脚本」「2.2.0+旧脚本（能跑则跑）」「2.2.0+改后脚本」，分离版本差异和代码差异。若走历史敏感分支，可查 `2.1.1/doc/source/whatsnew/v2.1.1.rst:16–19`（扩展 dtype 拼接、Arrow 字符串索引合并、Python CSV `usecols`+dtype 字典）、`2.1.2/doc/source/whatsnew/v2.1.2.rst:25–30`（resample `origin`、Numba groupby）及 `2.1.4/doc/source/whatsnew/v2.1.4.rst:24–36`（`apply(raw=True)` 和试验字符串路径等）。只对实际命中的分支加测，不把补丁当作改变业务口径的理由。
2. **逐层核对，不只看总额。**按源记录身份比对输入覆盖、接收/隔离和异常原因，再比对客户号原值与缺失、UTC 瞬时与上海月键、渠道桶、清洗结果和 Decimal。每条数据记录应可追到入账或隔离去向；一个记录有多个异常时，行数守恒按记录去重。按月、地区、渠道、币种逐格断言订单数、有效金额数及 Decimal 精确金额，另核对总计、报表补齐行和顺序。以独立的 Decimal 计算或人工期望复核，不把旧结果当唯一真值。把 dtype、分类字典和索引作为单独断言；不要用浮点容差比较账金额，也不要用 nullable dtype 的 pandas 内部哈希作跨版本唯一依据（`N22:507–508`）。工作簿另按第 5 节验收。任何旧逻辑漏计被纠正，须说明影响的行、金额和口径，由财务签核；禁止用无法解释的差异放行。
3. **本轮 2.2.0 准备。**锁定依赖与可回滚制品；正式源包 `pyproject.toml:31–39,72–74` 要求 Python ≥3.9，NumPy 按 Python 版本分别是 ≥1.22.4（<3.11）、≥1.23.2（3.11）、≥1.26.0（≥3.12），均 `<2`；核对所选 writer 的最低版本 openpyxl 3.1.0 / XlsxWriter 3.0.5（`pandas/compat/_optional.py:35–51`、`N22:439–499`）。PyArrow 不是当期核心依赖，但缺失或过旧时导入 pandas 会发 `DeprecationWarning`，按错误处理此警告的环境可能直接阻断启动；在同样的无 Arrow 镜像及 warnings 策略下验收，不全局屏蔽警告（`pandas/__init__.py:206–231`）。本轮关闭 `future.infer_string`，显式锁定生产 CoW 策略，留意 `PANDAS_COPY_ON_WRITE` 环境变量。建议先影子出表、不覆盖正式账；对照通过且异常追查链完整后再放行，保留旧环境、输入清单和输出以支持重跑。
4. **后续迁移单独立项。**按 **2.2.0 当时的发布说明**，3.0 计划默认 CoW、默认推断 Arrow 字符串（涉及索引、列名和未指定存储的 `dtype='string'`），并将 PyArrow 列为必需依赖；这些不是 2.2.0 的默认行为，也不能代替对未来实际目标版重查。先在 2.2.0 独立环境分别试 `mode.copy_on_write=True`、安装兼容 PyArrow 后试 `future.infer_string=True`，最后组合；试验推断采用 `string[pyarrow_numpy]` 的 NumPy 风格缺失语义，不等同于显式 `string[python]` 或 `string[pyarrow]`。核对 `isna()`、比较掩码、字符串方法、列名/索引、拼接/连接及空列；不靠 `dtype == object` 或缺失哨兵身份。2.2.0 的两种 Arrow 字符串存储改用 `large_string`，可选 Arrow 版本下限为 10.0.1，实际轮子、部署平台和上下游兼容性另测。依据：`N22:15–93,352`、`N21:42–53`、`pandas/core/arrays/string_.py:83–133`、`pandas/core/config_init.py` 的 `future.infer_string` 注册、`pandas/compat/_optional.py:39`。
5. **不要把三件 Arrow 选择绑在一起。**字符串推断选项、`dtype_backend='pyarrow'` 的结果存储、`engine='pyarrow'` 的 CSV 解析是不同开关。即使将来安装了 Arrow，也可先保留 C/Python CSV。若以后评估 Arrow 引擎，2.2.0 包装器先让 Arrow 读表、后处理 pandas 的 `dtype`；不能假定仅传 `dtype` 就阻止解析阶段吞掉前导零。核对 `converters`、`chunksize`、`thousands` 等不支持项、回调契约、缺失标记和引号/表头行为，用原文本和已知数量验收；涉及客户号时，读完再转字符串不算修复。若另议 Arrow Decimal，独立验证 precision/scale、溢出、空值与聚合、导出，不把发行说明中的 Arrow 或数据库功能当 CSV 金额自动精确化的承诺。依据：`pandas/io/parsers/readers.py:173–197,374–398,428–437,485–502`、`pandas/io/parsers/arrow_parser_wrapper.py:58–118,185–257`、`N22:337,805,864–865`。
