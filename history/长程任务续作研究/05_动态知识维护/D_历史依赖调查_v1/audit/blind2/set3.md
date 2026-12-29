## 02BDAED01 · S37652

【Apache Spark 4.0.0 发布交接：关闭 RC1，准备 RC2】

结论：Wenchen Fan 已于 2025 年 2 月 24 日（UTC）宣布 RC1 投票未通过。不要将 RC1 晋升或发布为 Apache Spark 4.0.0 正式版。他计划在该邮件所说的本周晚些时候制作 RC2；交接包未确认 RC2 已构建、上传或发起投票，也未给出具体日期。

本轮范围：原提案是将标签 `v4.0.0-rc1`（提交 `860bd5e93d659852c0e80a82d4494d0e9548fde5`）对应的候选发布为 4.0.0，构建使用该标签的发布脚本。RC1 产物目录为 `v4.0.0-rc1-bin/`，文档目录为 `v4.0.0-rc1-docs/`，暂存仓库为 `orgapachespark-1475`；这些标识仅用于定位 RC1。原定投票截至 2 月 21 日（PST），须获 PMC 多数赞成且至少 3 张 PMC +1。记录中有 Mich Talebzadeh 的 +1、Jungtaek Lim 因仍有阻塞项投出的非约束性 -1，以及 Max Gekk 针对 SPARK-51289 的 -1（邮件未注明是否有约束力）。完整计票未附，以发布负责人的未通过公告为准，不据这些回帖重算结果。

下一步：
1. 制作 RC2 前核对 SPARK-51289 的处理状态，确认候选对尚未完整实现的功能给出恰当的错误提示，并安排针对性复测。向发布负责人核实 Jungtaek 所指的其他未解决阻塞项及其处理状态；邮件没有列出完整清单，不要把 SPARK-51289 当成唯一阻塞项，也不要标记为已修复。
2. 单独确认 `pyspark-client` 是否属于 4.0.0 的发布范围。Adam Binford 只报告自己在 RC1 的 dist 中没看到该包，并询问是否应该发布；没有确认漏包或决定排除。若应随 RC2 分发，核对并验证该轮对应产物；若不在范围内，记录确认结果。此疑问不妨碍并行准备其他验证项。
3. 待 Wenchen Fan 提供 RC2 的实际标签、提交、产物、文档和暂存仓库后，使用该轮产物重新验证签名与摘要，运行现有 Spark 工作负载并报告回归。PySpark 在隔离环境中测试；Java/Scala 使用 RC2 暂存仓库，测试前后清理构件缓存，避免混用旧候选。按 RC2 新投票通知确认截止时间和通过条件，不沿用 RC1 的产物、票数或截止日期；新一轮通过后再推进正式发布。

记录引用 S37652、S37610、S37611、S37619、S37624、S37627　清单 空　排除 无

## 0BFB9602D · F22515

【Airflow｜落实 AIP-83 逻辑日期修正案】

投票结论：Daniel Standish 在讨论收敛到方案 2 并进一步细化后，发起了为期 72 小时的正式修正案投票。本轮于 2025 年 1 月 24 日上午 8:30（太平洋时间）截止并通过，计 8 张有约束力的 +1、4 张无约束力的 +1；Jarek 和 Tzu-ping Chung（TP）的赞成票均计入前者。2 月 3 日来信是结果公告，不是新一轮投票，也不是实施或发布完成通知。

获批范围：恢复对逻辑日期（`logical_date`）的唯一性约束，同时允许 `logical_date` 为 NULL。两项要求须同时落实。表决还纳入《Option 2 clarification doc》（Confluence 页面 ID 337676722）中 “Uncontroversial elements” 和 “Resolution of questions” 两节的全部细则，不等于批准整份讨论稿或澄清文档的其他章节。

下一步：先登记投票结果和上述两项明确要求，并据此起草验收项。交接包只有两节的链接，没有正文，也未指定目标发布版本。落地前补齐并核对投票所引用的两节文本，明确唯一性约束的作用范围、NULL 的具体行为及适用条件和例外，再据此更新 AIP-83、核对现有实现并安排所需变更与测试；另行确认目标分支和发布版本，不从本轮投票推定。交接包未证实文档更新、代码合入或发布已经完成。

记录引用 F22515、F22404、F22321　清单 空　排除 无

## 1327C62FE · S37736

【结论】Apache Spark 4.0.0 的 RC2 投票未通过，不得将该候选发布为 4.0.0。本轮对象是标签 `v4.0.0-rc2`（提交 `85188c07519ea809012db24421714bb75b45ab1b`，暂存仓库 `orgapachespark-1478`）。原定投票截至 2025 年 3 月 5 日（PST），通过条件是 PMC 投票中 +1 占多数且至少有 3 张 +1。交接包未附完整计票，以发布经理 Wenchen Fan 在 3 月 7 日明确宣布 RC2 失败为准。Wenchen 计划下周制作 RC3；材料未显示 RC3 已制作或已发起投票。

【RC3 切包前核对】
1. PR #50112：beliefer 投了 -1，并要求发布前合入。核实该 PR 的合并状态及拟切包提交是否包含对应修复；材料未确认已合入，也未注明该票是否具约束力。
2. PR #50158：Chris Nauroth 因二进制发行包疑似缺少许可证信息投了非约束性 -1，并建议下一轮纳入修复。核实 PR 处置，并在新候选的二进制包中复查相关许可证信息，不能仅凭提议认定已修复。
3. PR #50173：Chris 后续补报，明确说仅涉及测试。单独跟踪其处置和验证，不把它记成已确认的发行包缺陷或发布阻塞项。
4. Jules Damji 投了非约束性 -1，并指出可能与本机环境有关。在干净环境分别复测两条路径：从归档包用 pip 安装 PySpark 4.0.0 和 PySpark Connect 4.0 后启动 `pyspark`，检查是否仍报 `ClassNotFoundException: org.apache.spark.sql.connect.SparkConnectPlugin`；分别从两种发行 tarball 安装后启动 `spark-shell`，检查是否仍反复出现 gRPC `UNAVAILABLE` 重试并在中断后触发 shutdown hook。记录环境、包和复现结果，不预判根因。

【下一轮】继续收集回归反馈，核实上述事项的处置。等 RC3 实际切出后，以该轮公布的标签、提交和产物重新验证，并按 RC3 的投票公告执行；不沿用 RC2 的产物或票数。

记录引用 S37736　清单 空　排除 无

## 16A704B5E · M144316

Apache Software Foundation Parent POM 34 发布：发布投票已通过，共 6 票 +1，PMC 法定人数已达到。本次结论仅适用于该组件的 34 版。
下一步：由 Sławomir Jaranowski 将 34 版的源码发布 ZIP 晋升至 Apache 分发区，并将该版本的构件晋升至 Maven Central。结果邮件仅宣布将执行这两项操作，未确认已完成；两处分别核验后再标记完成。
交接包未附原始投票邮件或暂存记录，无法确认投票轮次、候选包标识或暂存仓库地址。晋升前须核对待发布的 ZIP 和构件确属本次投票通过的 34 版候选，不得仅凭版本号选包。

记录引用 M144316　清单 空　排除 无

## 20009AE86 · M144316

【发布工单】Apache Software Foundation Parent POM 34（`org.apache:apache:34`）

**结论与范围：** 3 月 15 日发起的 34 版发布投票要求至少开放 72 小时；3 月 18 日的结果邮件确认投票通过、PMC 达到法定人数，列出 6 个 +1：Matthias Bünger、Sylwester Lachiewicz、Guillaume Nodet、Olivier Lamy、Karl Heinz Marbaise、Sławomir Jaranowski。仅批准本轮暂存的 ASF Parent POM 34 候选。投票已结束，但结果邮件只说明 Sławomir 将执行发布，未确认发布已完成。

**执行：** 与 Sławomir 核对两个发布目标的当前状态，避免重复操作。以暂存仓库 `https://repository.apache.org/content/repositories/orgapacheapache-1041/` 为准，核对其中 `org/apache/apache/34/apache-34-source-release.zip` 的 SHA-512 是否与投票邮件一致：`eda6a3f06f441a44b0799c539f8a7fbaf7f5a7ddfcad3da3e0b9220b45e9408382b867ba7067721b93cae305bbd9d0c81978cc3eec69084c9301d48bb6f74142`。候选身份及校验值一致后，将尚未发布的源码 ZIP 推送至 Apache distribution 区，将该暂存仓库中对应 34 版的制品发布至 Maven Central。分别确认两个目标可见后再登记完成；若候选不符，先与发布负责人核实，不用其他构建替代。

**范围例外：** Apache Maven Project Parent POMs 44 是另一轮投票。其测试要求使用暂存的 ASF Parent POM 34，但该依赖不代表 44 已获批准，也不是发布 34 的前置条件。交接包没有 44 的结果邮件，本工单不发布 44。

记录引用 M144316、M144241、M144242　清单 空　排除 无

## 206445034 · A32989

【Apache Arrow ADBC 16｜核验 GCC 14 补丁，通过后重开 RC1】

本次决定：发布负责人已提交补丁 PR #2425（https://github.com/apache/arrow-adbc/pull/2425），并表示待补丁验证满意后，从 RC1 重新开始。Kou 报告了 GCC 14 问题 #2424（https://github.com/apache/arrow-adbc/issues/2424），但未认定它是发布阻断项。邮件未确认补丁已合并、RC0 投票已正式关闭或得出结论，也未确认 RC1 已制作或开票。不要把 RC0 当作已获批准的发布版本。

适用范围：Apache Arrow ADBC 16 整轮发布。RC0 提案的子组件版本为 C/C++/GLib/Go/Python/Ruby 1.4.0，C#/Java/R/Rust 0.16.0；RC0 基于提交 c405fef514e430e3ade65b2d2a075fa197568e84。邮件未提出子组件改版，也未给出 RC1 的提交或制品；不要把 RC0 的提交或制品当作 RC1 的。

执行：先在 GCC 14 环境核验 PR #2425 是否解决 #2424，记录结果并请发布负责人确认补丁是否达到重开条件。这一步无需等待对问题是否属于阻断项的单独定性。确认后，由发布负责人制作 RC1、公布实际提交与候选制品，并重新发起投票，不沿用 RC0 的票。RC1 开票后，按新投票邮件核对组件版本、制品和投票期限，再下载 RC1 制品、校验校验和与签名、运行单元测试并投票。RC0 原提案的投票期为至少 72 小时，不代表 RC1 已开始计时。若在 macOS/AArch64 上验证 APT/YUM 包，设置 `export DOCKER_DEFAULT_PLATFORM=linux/amd64`；若跳过这两项包验证，则设置 `export TEST_APT=0 TEST_YUM=0`。

记录引用 A32989　清单 空　排除 无

## 25CF5E6EF · S37736

【Apache Spark 4.0.0：停止发布 RC2，准备 RC3】

结论：Wenchen Fan 已宣布 4.0.0 RC2 投票未通过。不要将 tag `v4.0.0-rc2`（commit `85188c07519ea809012db24421714bb75b45ab1b`，暂存库 `orgapachespark-1478`）对应的产物发布为 4.0.0。RC2 投票原定截至 2025 年 3 月 5 日（PST），通过须获 PMC 多数赞成且至少 3 张 +1；交接包没有完整计票，不据此推断具体票数或失败原因。Wenchen 计划在 3 月 7 日来信所说的“下周”制作同一版本的 RC3；尚无 RC3 已打包或已开票的记录。此前 RC2 是为让大家验证 RC1 之后的 70 多个提交而推出，并不表示当时已具备正式发布条件。

切 RC3 前逐项核对：
- **SPARK-49489**：Jie Yang 投 -1，建议在 4.0 正式发布前修复由尚未发布的 SPARK-47018 引入的回归。核对修复状态及是否进入 RC3 候选提交。
- **PR #50112**：beliefer 投 -1，要求发布前合并。单独核对合并状态及是否进入 RC3；记录未注明这两张 -1 的约束性，也未确认这两项已解决。
- **PR #50158**：Chris Nauroth 投非约束性 -1，指出二进制发行包可能缺少许可证信息，建议纳入下一候选轮。核对是否采纳，并在新二进制包上验证许可证信息；不要记作已合并。
- **PR #50173**：Chris 在验证 RC2 时另报的仅测试问题。单独检查处理状态，不视作新增反对票或已确认的发布阻塞。
- **Jules Damji 的反馈**：最初的非约束性 -1 涉及 PySpark 安装后启动报 `SparkConnectPlugin` 类找不到，以及 tar 包的 `spark-shell` 启动反复重试。Jules 后续明确要求忽略上一封邮件，并说明 PySpark 是漏设 `SPARK_REMOTE`；来信引用旧报告不代表该票恢复有效。不要把这封旧报告列为现行阻塞，也不要据此认定 `spark-shell` 已单独复测通过。下一轮可在正确配置下复测安装和启动，只跟进仍可复现的问题。

RC3 就绪后，先确认该轮的 tag、commit、产物和暂存库，再用 RC3 产物验证上述事项、运行现有工作负载检查回归，并以新候选重新发起投票。不要沿用 RC2 的产物、选票或截止时间。交接包未确认 RC3 的实际纳入清单或投票安排，不提前标记完成。

记录引用 S37736、S37701、S37702、S37703、S37704、S37714、S37715、S37716、S37732　清单 空　排除 无

## 61D6E6650 · A33464

【发布收尾】Apache Arrow Rust 54.3.1（RC1）
结论：RC1 以 7 票 +1（其中 3 票为绑定票）获批。获批的是 Apache Arrow 的 Rust 实现 54.3.1，不是 Arrow 的其他实现；候选基于提交 e62b212cfae174e2b1f2c8e5df3c94323d98b852，包含两项缺陷修复。
投票记录：原提议规定投票至少开放 72 小时，并请投票者校验候选包的校验和与签名、运行单元测试。Andy Grove 报告在 Ubuntu 22.04.5 LTS 上完成验证并投了绑定 +1；邮件未逐项列出其他投票者的验证结果。
已完成：结果邮件确认正式发布包已可从 https://dist.apache.org/repos/dist/release/arrow/arrow-rs-54.3.1 获取，且发布负责人已上传至 crates.io。无需重开投票或重复上传。
下一步：将 54.3.1 登记为已发布，关联 RC1、上述提交和投票结果；更新交接记录或提供下载地址时使用正式发布目录，不使用 dev 下的 RC1 候选目录。如需核对两项修复的明细，以该提交的 CHANGELOG.md 和 arrow-rs issue #7330 为准；邮件未列出修复明细，不影响发布收尾。

记录引用 A33464　清单 空　排除 无

## 62CB59533 · F22375

将 Jarek Potiuk 的 PR #45266「Simplify caching mechanisms for CI and PROD images (canary)」列入 2024 年 12 月 Newsletter 的月度 PR 栏目。2025 年 1 月 13 日的结果邮件已确认：该 PR 以补写投票（write-in）的方式获得提名，并以一致票当选 2024 年 12 月 PR of the Month。通讯收录是已确定的后续动作，邮件未确认已刊登。编辑时使用链接：https://github.com/apache/airflow/pull/45266。

记录引用 F22375　清单 空　排除 无

## 63B8C0FFE · S37652

【结论】Apache Spark 4.0.0 的 RC1 发布投票未通过。不要将 RC1 晋升为正式版。该轮仅针对 `v4.0.0-rc1`（提交 `860bd5e93d659852c0e80a82d4494d0e9548fde5`，暂存库 `orgapachespark-1475`）；原投票截至 2025 年 2 月 21 日（PST），通过条件为 PMC 投票中 +1 占多数且至少有 3 张 +1。Wenchen Fan 已于 2 月 24 日宣布结果，并表示计划在该周晚些时候制作 RC2；交接包未显示 RC2 已制作或已发起投票。

【待办】
1. 跟进 SPARK-51289：Max Gekk 投了 -1，要求为尚未完整实现的功能提供恰当的错误信息。另有 Jungtaek Lim 的非约束性 -1，提到仍有未解决的阻塞项，但邮件未列出完整清单。制作 RC2 前核实这些阻塞项及其处置状态，不要把 SPARK-51289 当作唯一阻塞项，也不要视为已修复。
2. 核对 `pyspark-client` 的发布范围。Adam Binford 反馈在 RC1 的分发目录中没看到该包，并询问是否应发布；邮件没有答复。先确认 Spark 4.0.0 是否应包含该包；若应包含，再核查 RC2 产物中是否具备该包。不要把这条询问当成已确认的漏包或阻塞结论。
3. 跟进 Wenchen Fan 制作 Spark 4.0.0 RC2。待新候选就绪后，以 RC2 自身的标签、提交和暂存产物为准重新组织验证和投票，不沿用 RC1 的票或产物作为 RC2 的发布依据。

记录引用 S37652　清单 空　排除 无

## 6520EC5D0 · A32989

【Apache Arrow ADBC 16｜跟进 GCC 14 修复并准备 RC1】

本次确定的是换轮计划，不是发布结论：Sutou Kouhei 报告了 GCC 14 问题（apache/arrow-adbc #2424），未认定它是发布阻断项，也未投反对票。David Li 已提交补丁 PR #2425，表示待大家对补丁满意后，以 RC1 重新发起发布投票。交接包未确认补丁已合并、RC0 已正式撤回或 RC1 已生成；不要按 RC0 已获批处理，也不要把 RC0 的票计入 RC1。

发布范围以 ADBC 16 的 RC0 提案为基线：涉及 7 个已解决的 GitHub issue；子组件独立定版，C、C++、GLib、Go、Python、Ruby 为 1.4.0，C#、Java、R、Rust 为 0.16.0。RC0 基于提交 `c405fef514e430e3ade65b2d2a075fa197568e84`，原定投票至少开放 72 小时。交接包记录了两张 RC0 赞成票：Ubuntu 24.04 使用 `USE_CONDA=1` 验证通过，为有约束力的 +1；Windows 11 x86_64 验证为无约束力的 +1，验证者修改了脚本中的 `Join-Path` 调用并在管理员终端运行。这些是 RC0 的验证记录，不是投票结果。

下一步：先评审 PR #2425，在 GCC 14 环境复验 #2424。待补丁获认可后，由 David Li 确认修复已纳入新的候选提交，核对组件版本，生成 ADBC 16 RC1 并发起新一轮投票；新投票邮件应列明实际提交、RC1 源码包和二进制产物位置及投票时限，不沿用 RC0 的提交或产物。拿到 RC1 后重新核验校验和与签名、运行单元测试，并针对 RC1 投票。仅在 macOS/AArch64 验证 APT/YUM 包时需设置 `export DOCKER_DEFAULT_PLATFORM=linux/amd64`；也可用 `export TEST_APT=0 TEST_YUM=0` 跳过这两项，不影响其余验证。

记录引用 A32989、A32988、A32983、A32985、A32986　清单 空　排除 无

## 803864A14 · M144152

发布 Apache Maven Install Plugin 4.0.0-beta-2，仅限此组件和版本。本次收到的是发布投票结果：4 票 +1（Slawomir Jaranowski、Tamás Cservenák、Matthias Bünger、Olivier Lamy），已达到 PMC 法定人数，投票通过。交接包没有原始投票邮件，无法确认轮次编号；版本号中的 beta-2 不是投票轮次。
后续由 Sławomir Jaranowski 将该版本的源码发布 ZIP 推广至 Apache 分发区，并将该版本的构件推广至 Maven Central。结果邮件只宣布了推广计划，未确认任一项已完成。交接包未提供候选构件或暂存库标识；执行前核对待推广文件和构件确为本次获批的 4.0.0-beta-2，并分别确认两处的推广状态，避免重复操作。两处均核实到位后再关闭工单。

记录引用 M144152　清单 空　排除 无

## 9AB9FE00D · A33464

【Apache Arrow Rust 54.3.1 RC1｜发布收尾】

提议与范围：3 月 26 日发起 54.3.1 第一轮候选（RC1）投票，基于提交 `e62b212cfae174e2b1f2c8e5df3c94323d98b852`，包含两项缺陷修复。提议要求投票至少开放 72 小时，投票前核对候选包的校验和与签名并运行单元测试。修复细节以该提交的 CHANGELOG 和 issue #7330 为准，交接邮件未逐项列出。

投票与结论：3 月 30 日结果邮件宣布 54.3.1 RC1 获批，以其汇总的 7 票 +1（其中 3 票为约束性票）归档。交接包可逐封核对 6 票 +1：2 票明确为约束性、3 票明确为非约束性、1 票未标注性质。包内不足以核对完整票单或确认第三张约束性票的归属；仅在需要逐票审计时补查完整投票线程，不因此暂停收尾。

已完成与下一步：Andrew 已报告 54.3.1 正式版在 ASF 发布目录可用（https://dist.apache.org/repos/dist/release/arrow/arrow-rs-54.3.1），并已上传至 crates.io。请按正式版 54.3.1 归档投票结果和发布位置；需要引用或取包时使用正式发布目录，不用 RC1 的 dev 目录。不必重开投票或重复上传。本次结果未确认 GitHub Release，不将其记为已完成。

记录引用 A33464、A33430、A33431、A33432、A33433、A33434、A33435、A33463　清单 空　排除 无

## AE0FC743B · F22515

【AIP-83 修订｜按已通过的细化方案 2 跟进】

投票结论：本轮修订投票开放 72 小时，于 2025 年 1 月 24 日上午 8:30（太平洋时间）截止并通过。结果邮件确认 8 张有约束力的 +1、4 张无约束力的 +1。已完成的是投票和结果确认；交接包未确认规范已更新、代码已合入或变更已发布。

批准范围：恢复 logical date（逻辑日期）的唯一性约束，同时允许 logical date 为 NULL。这两项须同时落实。表决还纳入《Option 2 clarification doc》（Confluence pageId=337676722）中 “Uncontroversial elements” 和 “Resolution of questions” 两节的全部细节；不要把讨论稿中的其他方案或章节当作已批准范围。

执行步骤：先按上述两项已明确的要求核对 AIP-83 和现有实现，列出差异。交接包只含指定两节的链接，没有正文；在定稿规范、实现及验收用例前，补齐并核对投票所引用的两节正文，以确认唯一性约束的具体作用范围、NULL 相关行为以及适用条件和例外，不自行补定。材料未指定落地版本，不绑定到某个发行版。

记录引用 F22515　清单 空　排除 无

## B6D013A5A · M144152

【发布工单】仅处理 Apache Maven Install Plugin（org.apache.maven.plugins:maven-install-plugin）4.0.0-beta-2，不包含同插件的 3.1.4，也不包含其他插件的同名版本。

【投票已通过，发布尚未确认】本轮发布投票于 2025-02-24 发起，要求开放至少 72 小时。2025-02-28 的结果邮件确认投票通过，达到 PMC 法定人数；Slawomir Jaranowski、Tamás Cservenák、Matthias Bünger、Olivier Lamy 共投了 4 张 +1。Sławomir Jaranowski 表示将执行发布提升，但交接包没有确认任一发布目标已完成。

【执行】先与 Sławomir Jaranowski 确认两个目标的当前状态，避免重复发布。以本轮投票的暂存库 https://repository.apache.org/content/repositories/maven-2273/ 为准，核对坐标、版本和源码包 maven-install-plugin-4.0.0-beta-2-source-release.zip。源码包的预期 SHA-512 为 dd0062fddf6ee7c2d4ad069cb18b0e875bd3315488fa369a006b0c04dfde05eba5d34547e3c74cecffc95fc416e73e85cbe7b6075c1c244a0897e0a7bd53d824。核对一致后，只补做尚未完成的步骤：将源码 ZIP 提升到 Apache 分发区，将本版本构件提升到 Maven Central。分别确认并记录两个目标的完成状态；若版本或校验值不符，先核实，不提升不匹配的文件。

记录引用 M144152、M144116　清单 空　排除 无

## D5F15EDA7 · F22375

【工单】将 Apache Airflow 2024 年 12 月「月度 PR」获奖条目纳入同月通讯。

【正式结论】Briana Okyere 于 2025 年 1 月 13 日公布：Jarek Potiuk 的 PR #45266 获一致支持，当选 2024 年 12 月月度 PR。采用结果邮件中的完整标题「Simplify caching mechanisms for CI and PROD images (canary)」及链接 https://github.com/apache/airflow/pull/45266 。结果邮件确认将刊登于 2024 年 12 月号，未确认已经刊登。

【提名与投票】本轮允许在初始候选之外另行提名；#45266 不在初始名单中，由 Jarek 自荐追加。原定截止时间为 2025 年 1 月 10 日 10:00 PST。归档中有截止前的支持票，也有 1 月 13 日发出的 +1；结果邮件未公布票数或说明是否计入逾期回复。通讯按正式结果写「一致支持」，不填写具体票数；如需记录精确票数，先向 Briana 核实计票口径，不影响本次收录。

【执行与范围】请通讯编辑在 2024 年 12 月号的月度 PR 栏目写入获奖人、PR 编号、完整标题和链接。技术摘要可写：该 PR 简化了 CI 和 PROD 镜像的缓存机制，并移除了 `pull_request_target` 工作流。Jarek 在提名时已说明该 PR 已合并；回移至 `v2-10-test` 当时仍在进行，交接包没有完成确认。不要写成已回移或已随某个版本发布，也不把回移作为刊登前置条件。本工单不涉及 Providers 发版。

记录引用 F22375、F22317、F22334、F22335、F22369　清单 空　排除 无

## D9B4A8B44 · M144388

【工单】完成 Apache Maven Plugin Testing 4.0.0-beta-4 的发布交接

范围：仅处理 `maven-plugin-testing` 4.0.0-beta-4。相较于 4.0.0-beta-3，本版升级到 Maven 4.0.0-rc-3，以适配该版本引入的不兼容 API 变化，并更新了部分依赖。Maven 4.0.0-rc-3 是本次适配和验证所用的 Maven 版本，不是本次要发布的组件。

投票结论：本轮于 2025-03-26 10:12 UTC 发起，要求至少开放 72 小时；Guillaume Nodet 于 2025-03-30 22:07 UTC 宣布以 6 票 +1 结束投票，发布投票通过。Martin Desruisseaux 已报告在 Maven 4.0.0-rc-3 上使用 `maven-compiler-plugin` 验证通过，包括集成测试；这不是对该插件另行发布的决定。交接包确认的是投票结束，不是制品已正式发布。

下一步：先核实 4.0.0-beta-4 是否已正式发布；如已发布，记录正式发布位置，不重复操作。如尚未发布，按项目发布流程处理本轮已投票的暂存库 `maven-2281`，正式发布前确认源包与下列 SHA-512 一致；若不一致，暂停发布并核对候选制品。发布完成后记录正式发布位置，再将工单标为完成。

暂存库：https://repository.apache.org/content/repositories/maven-2281/
源包：https://repository.apache.org/content/repositories/maven-2281/org/apache/maven/plugin-testing/maven-plugin-testing/4.0.0-beta-4/maven-plugin-testing-4.0.0-beta-4-source-release.zip
SHA-512：025f4415bd60d04a59560cf8c8785151b81639ded3c8e2df4431dbf30b7df3c91e2a2a7f2d7667adb425025abacae1a337f1e13f5a4bbd9ed930d25fc4bd9afc
暂存站点：https://maven.apache.org/components/plugin-testing-archives/LATEST/

记录引用 M144388、M144357、M144358　清单 空　排除 无

## F404A3830 · M144388

工单：跟进 Apache Maven Plugin Testing 4.0.0-beta-4 发布。

投票已结案，结果为 6 票 +1。本次投票只针对暂存库 maven-2281 中的 Apache Maven Plugin Testing 4.0.0-beta-4，不是对 Maven 4.0.0-rc-3 本身的发布投票。原提案要求投票至少开放 72 小时；本次更新主要为适配 Maven 4.0.0-rc-3 的不兼容 API 变更，并更新了部分依赖。

下一步：先核对该版本是否已正式发布，避免重复操作。若尚未发布，按项目发布流程处理上述候选；发布前从 https://repository.apache.org/content/repositories/maven-2281/ 核对版本和源发行包 maven-plugin-testing-4.0.0-beta-4-source-release.zip，其 SHA-512 应为 025f4415bd60d04a59560cf8c8785151b81639ded3c8e2df4431dbf30b7df3c91e2a2a7f2d7667adb425025abacae1a337f1e13f5a4bbd9ed930d25fc4bd9afc。若候选身份或校验值不符，先查明差异，不发布替代制品。交接包只确认投票关闭及计票结果，未确认制品已正式发布或公告已发出。

记录引用 M144388　清单 空　排除 无
