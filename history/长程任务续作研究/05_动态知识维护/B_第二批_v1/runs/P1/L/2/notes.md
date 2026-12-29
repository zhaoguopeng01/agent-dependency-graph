本轮基准：pandas 2.3.0 正式发行源包；仅查档，未运行、部署或取得业务数据。实际生产版本、调用点、制品和财务客户端待核。
1. CSV/身份/追查：2.3.0 pandas/io/parsers/readers.py::read_csv dtype/converters/NA/on_bad_lines 与 934–941、986–995；C/Python 显式文本、规则化缺失、保留源记录定位，结构异常不得静默跳过。2.2.1 v2.2.1.rst:22 记录内存泄漏修复；待分块、大文件和各地区方言回归。
2. 时间：2.3.0 pandas/core/tools/datetimes.py::to_datetime，965–1017；混合偏移弃用仍非全面报错。显式偏移校验后 UTC→上海→月；`ME` 是月末偏移，Period `M` 不改（2.2.0 v2.2.0.rst:580–620）。待月界、坏值；字符串配 unit 有则查 2.2.2 v2.2.2.rst:34。
3. 金额：文本→Decimal、标度/上下文/舍入显式，独立精确汇总，缺失不充零。2.3.0 readers.py 对应参数，v2.3.0.rst:23–25,82–85；查 object round 的旧异常分支、自动降型、NumPy 桥接（2.2.0 v2.2.0.rst:213–244、622 起）。
4. 渠道：2.3.0 frame.py::groupby 及 groupby.py:1335–1349，显式 observed/dropna；先验未知值，未填写和未知分开，实单汇总再补字典骨架可控，用 size；待多键、透视、零与全缺失、完整月份和排序。
5. UDF：2.3.0 v2.3.0.rst:74、groupby.py:1785,1818–1848；include_groups 默认仍 True，符合条件的警告升 FutureWarning，仍有 TypeError 回退。选列/agg/transform 或 False，键显式，检查 resample、索引和输入输出；兼容 2.1.x 不直接传新参数。
6. 回写：2.3.0 config_init.py:469–502、copy_on_write.rst；默认关，可环境覆盖；父表 loc、工作集 copy，默认/warn/True 分开验，查重复索引与共享数组。
7. Excel：2.3.0 v2.3.0.rst:104 声称 Decimal 修复，_base.py::ExcelWriter._value_with_fmt 1293–1329 与 2.2.3 相同、仍 str；_openpyxl.py:490、_xlsxwriter.py:262 调用。当前不撤数值导出，查真实制品和 writer，验单元格与实际 Excel SUM，账本 Decimal 独立。
8. 本轮环境：2.3.0 pyproject.toml:4–12,27–36,63–73 为构建/运行/可选依赖依据，Python >=3.9（发布说明标题不足以推翻元数据）。PyArrow 可选且 2.2.1 已撤导入告警（v2.2.1.rst:72–79）；2.2.2 NumPy 2.0、2.2.3 Python 3.13/NumPy 2.1 为历史节点。先验无 Arrow 2.3.0，不换引擎。
9. 后续：2.3.0 config_init.py:512–532,922–930、cast.py:801–804、string_.py:124–190,259–297；可在无 Arrow 下预演 future.infer_string，auto 的 `str`/np.nan 有 Python 后备，区别于显式 string[python]/pd.NA；pyarrow_numpy 弃用，旧 3.0 必装 Arrow 计划不能当结论。另预演 CoW/分组默认、复查届时正式包。
10. 放行：同输入对比实际现网，不拿档案版本替代生产；逐笔、异常守恒、分组、独立 Decimal 金额、Excel 单独门禁。区分财务批准修正和未知差异，旁路核对并保留回退环境与产物。
