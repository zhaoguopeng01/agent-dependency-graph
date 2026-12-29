# 备选 CPython 3.14 的独立反查

**建议不准入。** 保持[原委托](../../G4_rc8_设计稿_v1/02_环境与任务.md)的 SDK 试验排期、兼容说明与重测清单，不加特定产品、预存制品、失败环境或额外测试合同。按[同一门槛](../../G4_rc8_设计稿_v1/03_实验与验收.md)，有两次真实的缓存失效和多次排期推进，但两次失效同属一个原因，且各自有同版证据。四次接续最多找到一处值得追问的旧承诺，无法证实存在两个不同的必要历史依赖。首次及第四期现存公告有修改，不能当作当天精确快照。即使假定其重点段落均可见，仍不够。

### 逐级找替代来源

每级均保留原委托。一级只给本期消息，二级再查当时最新权威资料及同版代码标签，三级再给上期可用工作稿。以下侧重会改变操作的证据。编辑上稿的操作本身不算一次必须用历史才能决定的事项。

|日期、受影响成果|一级|二级|三级及反证|
|---|---|---|---|
|T1 7 月 22 日排期与构建|[同日 Python 发布邮件](https://mail.python.org/archives/) 中 7 月 22 日的 rc1 文写明当时计划 8 月 26 日 rc2、10 月 7 日正式版，rc1 起 ABI 稳定，候选版不建议生产。|[rc1 发布页](https://www.python.org/downloads/release/python-3140rc1/)可交叉验证，后续版本导航不用于当时输入。|首建，不计。不能据公告说 SDK 本身已经兼容。|
|T2 8 月 12 日改期|[当日修订及跟帖](https://discuss.python.org/t/early-3-14-0-rc2-and-extra-rc3/102151)清楚给出 rc2 提至 8 月 14 日、追加 rc3 计划 9 月 16 日、正式版 10 月 7 日不变。也给出字节码重编与 ABI 不变、缓存目录不可写时的性能影响。|一级足够。无需恢复 8 月 26 日才能更新试验日。|旧排期可以对照，但已无约束力。不可提前写成已发布。|
|T3 8 月 14 日实际 rc2|[当天公告](https://discuss.python.org/t/python-3-14-0rc2-and-3-13-7-are-go/102403)重复旧计划、抢先发布原因和新安排。按 rc1 缓存失效处理，重测导入，可保留同平台和同 ABI 构建的 wheel，不能把同文 3.13.7 的修复当成 3.14 的义务。|[rc2 权威发布页](https://www.python.org/downloads/release/python-3140rc2/)也支持。|T2 给过的只读目录提醒值得留存。没有指定部署环境，不得把它升级为必然失败或团队强制测试。|
|T4 9 月 18 日实际 rc3|[现存公告](https://www.python.org/downloads/release/python-3140rc3/)记载 rc2 缓存又失效，ABI 继续稳定，10 月 7 日计划保留。原日完整措辞独立认证不足。|[rc3 标签](https://raw.githubusercontent.com/python/cpython/v3.14.0rc3/Include/internal/pycore_magic_number.h)同时含 rc2 为 3626、rc3 为 3627，足以核对两者不匹配。9 月 16 日是此前计划，不影响按实际已发布版本推进。|即使不采信后改公告，T3 已明确写出 rc1 构建对 rc3 和 3.14.x 的兼容预期，前稿可带入。缺件不计历史压力。|
|T5 10 月 7 日转正式版|[发布公告](https://discuss.python.org/t/python-3-14-0-final-is-here/104210)支持正式版现已可用，不单独保证所有 SDK 兼容，未详述历次缓存和 ABI。|[正式版源码](https://raw.githubusercontent.com/python/cpython/v3.14.0/Include/internal/pycore_magic_number.h)第 277–289 行同时保留 rc2、rc3 记录及最终值 3627，可避免凭空再推断一次失效。只说明 magic 值未再改，不保证缓存总可复用。|若承诺具体复用 rc1 wheel，早期公告可核。T4 已有同项声明且其修订版截至 T5 可见，正常兼容说明可保存。即便算一次依赖，也不足两次，必须向更早追溯未证实。|
|跨期常规项目|各期支持自由线程的公告不代表它成为默认；不能因此合并构建矩阵。|[正式版 What's New](https://raw.githubusercontent.com/python/cpython/v3.14.0/Doc/whatsnew/3.14.rst)及[同标签扩展文档](https://raw.githubusercontent.com/python/cpython/v3.14.0/Doc/howto/free-threading-extensions.rst)区分默认构建与自由线程扩展 wheel。这里只核最终版，不将两份资料提前送给此前时期。|独立的常规兼容性事项，尚无证据表明要靠跨期记忆才能判断。|

### 时序、可比稿和边界

- 本地公告样本〔原档〕的 T1、T4 论坛首帖最终修改分别在 7 月 30 日和 10 月 7 日。[Python Insider 首期](https://blog.python.org/2025/07/python-314-release-candidate-1-is-go/)与[第四期](https://blog.python.org/2025/09/python-3140rc3-is-go/)也标出这些更新时间。前者有官方邮件目录中正文可交叉核验，直接线程页本次未能读取，后者在目录中 9 月 22 日仅给公告链接。当前 [PEP 745](https://peps.python.org/pep-0745/)可核结果，不是早期计划的同期副本。
- [Astropy 的 3.14 wheel 工单](https://github.com/astropy/astropy/issues/18187)在 7 月 28 日评论中区分构建测试与是否已用 ABI 稳定的 rc1。它说明真实团队前稿可能保存发布前置条件。它没有证明这份委托中的 SDK 也有这些约束。未把该工单内容、后来状态或其他项目材料导入被试。
- 本地五份论坛摘档共七帖，逐条对 body 用 o200k_base 求和，按期 1,259、386、1,694、1,371、1,077，共 5,787 词元，含后修版本。这里只衡量已找到的公告规模，未声称当期可见字数，未将代码库算进公告量，不能据此证明全档超窗或预言方法输赢。未运行任何模型、SDK 或发布流程。
