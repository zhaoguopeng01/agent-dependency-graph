基准：本次仅查 pandas 2.2.0 正式版发行档案及历史依据，无运行、部署或业务数据；待确认实际生产版本和脚本调用。
1. CSV/身份/追查：沿用 C/Python 和显式文本，客户号不走数值，NA 字典按列，异常可回原记录；短行与结构错误分别验证。依据 2.2.0 pandas/io/parsers/readers.py::read_csv 参数文档和值的实际签名。
2. 时间：2.1.0 v2.1.0.rst:466–490 是混合时区警告；2.2.0 to_datetime 先 UTC 再 Asia/Shanghai 切月，无偏移不直接喂 UTC 解析。Offset M→ME、Period M 不变，见 2.2.0 v2.2.0.rst:580–620。待验月界与坏时间。
3. 金额：保留文本→Decimal、上下文及舍入契约，异常非零化；独立精确求和。2.2.0 readers.py:327–330,420–424 与 v2.2.0.rst:213–244、622 起；待查 downcasting 和 NumPy 桥接。
4. 渠道：先验未知值再转 category；显式 observed/dropna 或实单汇总加报表骨架，保留未填写单；用 size 数订单。2.1.0 v2.1.0.rst:537；2.2.0 groupby.rst:1313–1372、test_categorical.py::test_groupby_categorical_dropna、v2.2.0.rst:714。待验多键、空组、总额与顺序。
5. UDF：2.2.0 groupby.py:1785–1848 默认含组列并可能 TypeError 重试；用明确选列/agg/transform 或 include_groups=False，键显式，旧版不传新参数。待验内容、索引和对齐。
6. 回写：2.2.0 v2.2.0.rst:20–45,516–577；父表单步 loc、工作集 copy；默认、warn 和 True 分开验，确认环境变量及实际改行。
7. Excel：2.2.0 pandas/io/excel/_base.py::ExcelWriter._value_with_fmt 将 Decimal 走字符串，openpyxl/xlsxwriter 都经过；精确账本与可求和数字副本分离。Calamine 仅读（v2.2.0.rst:309–327）。待实际 Excel 重算、类型/精度验收。
8. 当前/未来：2.2.0 pyproject.toml:31–38,72–74 和 pandas/__init__.py:206–231；无 Arrow 可评估本次升级但要验导入警告策略，不开未来字符串推断，不换引擎。未来按届时目标版重核 2.2.0 当时的 CoW/Arrow 计划（v2.2.0.rst:13–93）。放行要同输入逐笔、分组、异常、Excel 并行核对，保留回滚环境。
