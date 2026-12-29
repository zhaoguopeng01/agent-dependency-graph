## 1550F434B7 · S37652

【Apache Spark 4.0.0：关闭 RC1 投票，准备 RC2】

结论：Wenchen Fan 已于 2025 年 2 月 24 日宣布 RC1 投票失败，不得将 RC1 提升为 Apache Spark 4.0.0 正式版。该轮投票仅针对标签 `v4.0.0-rc1`（提交 `860bd5e93d659852c0e80a82d4494d0e9548fde5`）及其候选产物（暂存库 `orgapachespark-1475`），原定于 2 月 21 日（PST）截止，通过条件为 PMC 票中过半数为 +1、且至少有 3 张 PMC +1。记录有 Mich Talebzadeh 的 +1、Jungtaek Lim 因仍有阻塞项投出的非约束性 -1，以及 Max Gekk 针对 SPARK-51289 投出的 -1。交接包没有完整计票，以发起人宣布的失败结论为准。

下一步：
1. 跟进 SPARK-51289，为尚未完整实现的功能提供恰当的错误提示，并在 RC2 中验证。向发布负责人核对 Jungtaek 提到的仍未解决的阻塞项；交接包没有逐项列明，不要把 SPARK-51289 当作唯一阻塞项。
2. 核实 4.0.0 的发布范围是否包含 `pyspark-client`。Adam Binford 只报告在 RC1 的分发目录中没看到该包，并询问是否应发布；邮件未确认这是漏包或阻塞项。若确认在发布范围内，打包时纳入并验证 RC2 分发物；否则不据此加包。
3. Wenchen 计划于 2 月 24 日所在周稍晚制作 Spark 4.0.0 RC2；目前没有 RC2 已制作或已发起投票的记录。确认阻塞项处置和打包范围后，按 RC2 实际标签、提交和产物发起新一轮投票，不沿用 RC1 票数或暂存库。用 RC2 产物复测现有 Spark 工作负载及 PySpark、Java/Scala 流程；测试前后清理 Java/Scala 构件缓存，避免误用 RC1。待新一轮投票通过后，再推进正式发布。

记录引用 S37652、S37610、S37627　清单 空　排除 无

## 202B09A3B3 · S37736

Apache Spark 4.0.0 发布交接：停止 RC2 发布，准备 RC3。

【结论与范围】Wenchen Fan 于 2025-03-07 确认 RC2 未通过，不得将本轮候选包发布为 Apache Spark 4.0.0。本轮仅针对标签 `v4.0.0-rc2`（提交 `85188c07519ea809012db24421714bb75b45ab1b`，暂存库 `orgapachespark-1478`）。原投票截至 3 月 5 日（PST），通过条件是 PMC 赞成票占多数且至少 3 张 +1。交接包没有完整计票，不推断具体票数或未通过的计票原因。Wenchen 表示计划在 3 月 7 日邮件所说的「下周」制作 RC3；材料未显示 RC3 已打包或已发起投票。

【RC3 准备事项】
1. 核对 PR #50112 的合入状态及是否进入 RC3。Beliefer 投了 -1，并提出应在正式发布前合入；材料没有注明该票是否有约束力，也没有确认 PR 已合入。
2. 核对二进制分发包的许可证信息（PR #50158）。Chris Nauroth 据此投了非约束性 -1，并建议下一轮纳入该修复；在打包前确认处理结果，不把建议当成已批准或已合入。另跟踪 PR #50173：Chris 在 RC2 验证中追加报告，明确说它只是测试问题；单独核对处理状态，不把它列为已认定的发布阻塞项。
3. 复测 Jules Damji 非约束性 -1 中的两类问题：从归档包用 pip 安装 PySpark 和 PySpark Connect 后，启动 `pyspark` 报 `ClassNotFoundException: org.apache.spark.sql.connect.SparkConnectPlugin`；从两种分发 tarball 安装后，启动 `spark-shell` 出现 gRPC `UNAVAILABLE` 重试，随后手动中断并触发 shutdown hook。在干净环境中分别复测并记录结果；报告者提到可能与本地环境有关，根因未确认。
4. 待 RC3 实际产出后，核对该轮自己的标签、提交、制品和暂存库，确认上述事项的处理状态，并使用 RC3 制品复测后进入新一轮投票；不得沿用 RC2 的制品或票数。

记录引用 S37736、S37701　清单 空　排除 无

## 2233242084 · M144388

推进 Apache Maven Plugin Testing 4.0.0-beta-4 的发布。本轮提案主要是升级到 Maven 4.0.0-rc-3，以适配该版本引入的不兼容 API 变更，另有若干依赖更新。3 月 26 日开启投票，要求至少开放 72 小时；3 月 30 日结果邮件确认以 6 票 +1 结束投票。本轮发布表决已通过，但交接包未确认制品、站点或公告已发布。
执行时仅处理本轮获表决的 4.0.0-beta-4 候选，不将 Maven 4.0.0-rc-3 本身纳入发布范围。先核实暂存库 https://repository.apache.org/content/repositories/maven-2281/ 及正式发布状态，避免重复发布。若尚未发布，确认候选源码包 maven-plugin-testing-4.0.0-beta-4-source-release.zip 的 SHA-512 与投票记录一致（025f4415bd60d04a59560cf8c8785151b81639ded3c8e2df4431dbf30b7df3c91e2a2a7f2d7667adb425025abacae1a337f1e13f5a4bbd9ed930d25fc4bd9afc），再按项目发布流程推进，并核实制品、站点和公告的完成状态。若候选不符，不要用其他构建替代本轮候选，先核实差异。

记录引用 M144388、M144357　清单 空　排除 无

## 422405D6D3 · A33464

将 Apache Arrow Rust 54.3.1 的发布工单更新为「RC1 投票通过，正式版已发布」。

范围：仅限 Apache Arrow Rust 54.3.1。获批候选为 RC1，基于提交 `e62b212cfae174e2b1f2c8e5df3c94323d98b852`，包含两项缺陷修复（见 issue #7330）。

投票与结论：3 月 26 日发起提议，投票窗口至少 72 小时；当时要求核验候选包的校验和与签名，并运行单元测试。Andy Grove 报告在 Ubuntu 22.04.5 LTS 上完成验证并投出有约束力的 +1。3 月 30 日结果邮件确认共收到 7 张 +1，其中 3 张有约束力，发布获批。

已完成及交接动作：结果邮件确认正式版已在 Apache 发布目录提供，且已上传 crates.io。归档投票结果和发布位置；下游取包使用正式版目录 https://dist.apache.org/repos/dist/release/arrow/arrow-rs-54.3.1 或 crates.io 上的 54.3.1，不要将 dev 目录中的 RC1 候选包当作正式版。不需要重开投票或重复上传。

记录引用 A33464、A33430、A33463　清单 空　排除 无

## 4B9B398E10 · A32989

【Apache Arrow ADBC 16：审核 GCC 14 修复，确认后重开 RC1】

本次确定的是重开候选轮次的条件，不是发布结论。Kou 在 RC0 审查中报告 GCC 14 问题（#2424），未判定它是否阻塞发布。David Li 已提交补丁 PR #2425，并表示待补丁审查满意后，从 RC1 重新开始。交接包未确认补丁获认可或合入，也未记录 RC0 正式撤回、投票结果或 RC1 已发起；不要据此发布 RC0，也不要把 RC0 的验证或投票当作 RC1 的结果。

执行步骤：
1. 审查 PR #2425，验证它是否解决 #2424 的 GCC 14 问题。未达成认可前，不启动 RC1；获认可后，由 David Li 按计划重开 Apache Arrow ADBC 16 的 RC1。
2. RC0 的基线提交为 c405fef514e430e3ade65b2d2a075fa197568e84。其提议范围及独立版本为：C、C++、GLib、Go、Python、Ruby 均为 1.4.0；C#、Java、R、Rust 均为 0.16.0。来信未宣布组件范围或版本号变动；以此为待核对基线，在发起 RC1 投票前确认包含获认可修复的提交、各组件版本和 RC1 产物，不沿用 RC0 提交或产物作为 RC1 的依据。
3. RC1 发起后，下载并验证该轮产物的校验和、签名，运行单元测试，再对 RC1 单独投票（+1、+0 或 -1，-1 附理由）。RC0 公告规定该轮投票至少开放 72 小时；重开时在 RC1 公告中明确本轮投票时限，不沿用 RC0 已经过的时间。按原公告的验证说明，在 macOS/AArch64 上验证 APT/YUM 包时设置 `export DOCKER_DEFAULT_PLATFORM=linux/amd64`；也可用 `export TEST_APT=0 TEST_YUM=0` 仅跳过这两类包的验证，不跳过其余检查。

记录引用 A32989、A32983　清单 空　排除 无

## 5C7DB533EF · S37652

工单：关闭 Apache Spark 4.0.0 RC1 发布投票，跟进 RC2。

结论：Wenchen Fan 已于 2025-02-24 宣布 RC1 投票未通过。不要将 RC1 产物作为 Apache Spark 4.0.0 正式版发布。该结论仅适用于本轮候选 `v4.0.0-rc1`（提交 `860bd5e93d659852c0e80a82d4494d0e9548fde5`，暂存仓库 `orgapachespark-1475`）。Wenchen 表示计划在该邮件发出当周晚些时候制作 RC2；交接包没有显示 RC2 已制作、已发起投票或已获批准。

投票记录：原提案是将 RC1 发布为 4.0.0，投票截至 2025-02-21（PST），通过条件为 PMC 的 +1 票占多数且至少有 3 张 +1。邮件串可见 Mich Talebzadeh 投 +1；Jungtaek Lim 因仍有未解决的阻塞项投非约束性 -1；Max Gekk 因未完整实现的功能需要恰当的错误提示（SPARK-51289）投 -1。交接包未提供完整计票，不据此推断具体未达哪项门槛。

后续执行：跟进 SPARK-51289，确认错误提示是否已在拟用的 RC2 提交中修复；向发布负责人核对其余未解决阻塞项的清单及处置状态。Adam Binford 报告在 RC1 分发目录中未看到 `pyspark-client`，并询问是否应该随版发布；先确认该包是否属于 4.0.0 的预定发布范围，若属于，再核验 RC2 分发件中是否包含它，不将该疑问直接记为已确认的阻塞项。待发布负责人提供 RC2 的标签、提交及产物位置后，按 RC2 实物验证并跟进新一轮投票；不要沿用 RC1 的产物或票数。

记录引用 S37652、S37610　清单 空　排除 无

## 70DE5BDC77 · M144152

发布工单：Apache Maven Install Plugin 4.0.0-beta-2

结论：2025-02-24 发起的 4.0.0-beta-2 发布投票（开放至少 72 小时）已于 2025-02-28 宣布通过。结果邮件列出 4 张 +1：Sławomir Jaranowski、Tamás Cservenák、Matthias Bünger、Olivier Lamy；PMC 法定人数已达到。批准范围仅限本轮暂存的 4.0.0-beta-2，不包括用于变更比较的 4.0.0-beta-1。

执行：由 Sławomir Jaranowski 按结果邮件推进。先核实是否已经晋升，避免重复操作；若尚未完成，从 Apache 暂存仓库 maven-2273（https://repository.apache.org/content/repositories/maven-2273/）核对本轮版本及源码包 maven-install-plugin-4.0.0-beta-2-source-release.zip。该源码包的 SHA-512 应为 dd0062fddf6ee7c2d4ad069cb18b0e875bd3315488fa369a006b0c04dfde05eba5d34547e3c74cecffc95fc416e73e85cbe7b6075c1c244a0897e0a7bd53d824。核对无误后，将源码 ZIP 晋升至 Apache 分发区，将该版本的构件晋升至 Maven Central，并分别确认可获取后登记完成。

当前状态：已确认投票通过；结果邮件只承诺执行晋升，交接包没有两处发布均已完成的凭据。

记录引用 M144152、M144116　清单 空　排除 无

## 7CF0FC4204 · F22375

在 Airflow 2024 年 12 月通讯中刊登该月的「PR of the Month」获奖条目：Jarek Potiuk 的 [PR #45266：Simplify caching mechanisms for CI and PROD images (canary)](https://github.com/apache/airflow/pull/45266)。

投票记录：1 月 6 日发起投票，初始候选为 #44332、#44972、#44712、#45106、#44899，同时允许在邮件线程中另提候选；投票截止时间为 2025 年 1 月 10 日 10:00 PST。#45266 不在初始名单内，由 Jarek Potiuk 另行提名。1 月 13 日的结果邮件已宣布 #45266 一致票当选。

执行时仅将 #45266 列为本月获奖 PR，核对 PR 编号、标题、作者和链接。结果已公布；结果邮件确认将刊登该 PR，但未确认通讯已发布。

记录引用 F22375、F22317　清单 空　排除 无

## 8260A18113 · S37736

【结论】Apache Spark 4.0.0 的 RC2 未通过投票，不得将该候选推进为正式版。本轮对象是标签 `v4.0.0-rc2`（提交 `85188c07519ea809012db24421714bb75b45ab1b`，暂存库 `orgapachespark-1478`）。原投票截至 3 月 5 日（PST），通过须获 PMC 多数赞成且至少有 3 张 PMC +1。Wenchen Fan 已宣布本轮失败，并计划于 3 月 7 日邮件所说的“下周”制作同一版本的 RC3；交接包没有完整票数，也没有 RC3 已制作、已开票或 4.0.0 已发布的记录。

【切 RC3 前】逐项核实反馈和纳入范围，不要把提议当作已合并或已决定纳入：
1. PR #50112：beliefer 投了 -1，要求发布前合并；记录未注明该票是否有约束力。向发布负责人确认合并状态及是否纳入 RC3，不要把该要求写成已确认的合入结论。
2. PR #50158：Chris Nauroth 投了非约束性 -1，指出二进制发行包可能缺少许可证信息，并建议纳入下一轮。核实许可证问题及修复是否纳入；若纳入，用新候选的二进制包验证。
3. PR #50173：Chris 在 RC2 验证中另报的纯测试问题，不是新增投票，也未被定为发布阻塞项。单独跟踪其处理和纳入状态。
4. Jules Damji 投了非约束性 -1。其报告是 PySpark 4.0.0 和 PySpark Connect 4.0 的 pip 安装成功，但启动 `pyspark` 时找不到 `org.apache.spark.sql.connect.SparkConnectPlugin`；两种发行 tarball 的 `spark-shell` 启动也出现 gRPC 重试循环并在中断后退出。报告者提示可能与本地环境有关；先在干净环境分别复测并记录结果，不先认定为发行包缺陷。

【RC3 验证】可先准备上述复测；待发布负责人给出 RC3 的实际标签、提交和候选产物后，再用新包复验启动问题及已纳入的修复，并按新一轮投票通知验证，不沿用 RC2 的产物或票数。

记录引用 S37736、S37701、S37732　清单 空　排除 无

## 84B8816530 · F22515

【工单】落实 AIP-83 关于 logical date 唯一性的修订

【投票结论】Daniel Standish 于 1 月 21 日发起为期 72 小时的修订投票。结果邮件确认，投票于 2025 年 1 月 24 日 08:30（太平洋时间）截止并通过：8 张有约束力的 +1，4 张无约束力的 +1。交接包确认的是修订获批，未确认文档已更新、代码已合并、迁移已执行或版本已发布。

【批准范围】以细化后的方案 2 为准：恢复 logical date 的唯一性约束，同时允许 logical date 为 NULL。本次表决还明确纳入《Option 2 clarification doc》（Confluence pageId=337676722）中 “Uncontroversial elements” 和 “Resolution of questions” 两节的全部细节；不要把其他讨论方案或该文档的其他章节当成已批准要求。

【执行】先将上述两项明确要求登记到 AIP-83 实施任务，并核对 AIP 文档和现有实现是否已落实。交接包只有两节的链接，没有正文；在敲定数据库约束、迁移和验收用例前，先取得并核对投票所引用的两节正文，确认唯一性适用范围、NULL 处理及任何条件和例外，再据此补齐文档、实现和测试。交接包未指定目标发布版本或分支，排入具体版本前需另行核实；不影响先登记和核对已明确的要求。

记录引用 F22515、F22401　清单 空　排除 无

## 8CF101E21E · F22375

【Airflow 社区通讯｜2024 年 12 月月度 PR】在 2024 年 12 月刊中刊登获奖者 Jarek Potiuk 及其获奖作品 [PR #45266：Simplify caching mechanisms for CI and PROD images (canary)](https://github.com/apache/airflow/pull/45266)。Briana Okyere 已于 2025 年 1 月 13 日发出结果公告，确认该 PR 一致获选；通讯收录是下一步，交接包未显示已刊登。

【投票口径】1 月 6 日的征票邮件列出了五个初始候选，也允许另行提名。#45266 不在初始名单内，由 Jarek 在回帖中补充提名，随后收到多条 +1。原定截止为 1 月 10 日上午 10 点 PST，交接记录中也有截止后发出的支持回帖。刊登以正式结果公告为准；材料未说明哪些回帖计入，不写具体票数，也不把这些回帖视为延长投票的依据。

【技术表述范围】可简述该 PR 简化了 CI 和生产镜像的缓存机制，并移除了 `pull_request_target` 工作流。Jarek 在提名回帖中说明 PR 已合并，但回移至 `v2-10-test` 当时仍在进行；本工单只处理通讯收录，不把回移写成已完成，也不将其设为刊登前置条件。

记录引用 F22375、F22317、F22371　清单 空　排除 无

## BDD86ED5C6 · A33464

【工单】登记 Apache Arrow Rust 54.3.1 发布结果并关闭 RC1 投票事项。
范围：仅限 Apache Arrow Rust 54.3.1。该版本包含两项缺陷修复；获批候选为第 1 轮（RC1），基于提交 e62b212cfae174e2b1f2c8e5df3c94323d98b852。
提议与投票：3 月 26 日发起 RC1 投票，要求核验候选包的校验和与签名、运行单元测试，投票窗口至少 72 小时。结果邮件引用了 Andy Grove 在 Ubuntu 22.04.5 LTS 上验证后投出的绑定 +1。
结论与已完成动作：3 月 30 日结果邮件确认发布获批，共 7 张 +1，其中 3 张为绑定票。邮件确认正式发布包已可从 https://dist.apache.org/repos/dist/release/arrow/arrow-rs-54.3.1 获取，发布人也已上传至 crates.io。
下一步：将 54.3.1 标记为已发布，记录获批轮次、提交和票数，并在交接记录中引用正式发布地址，不要用 RC1 开发分发地址替代。不需要重开投票或重复上传。

记录引用 A33464、A33430　清单 空　排除 无

## C1260260F6 · M144316

【发布工单】Apache Software Foundation Parent POM 34（org.apache:apache:34）

结论：2025-03-15 11:55 UTC 发起的 34 版发布投票已于 2025-03-18 18:11 UTC 宣布通过。投票开放时间超过要求的 72 小时，共有 6 票 +1，达到 PMC 法定人数。赞成者为 Matthias Bünger、Sylwester Lachiewicz、Guillaume Nodet、Olivier Lamy、Karl Heinz Marbaise 和 Sławomir Jaranowski；Sławomir 的单独回帖已计入这 6 票，不另计。

执行范围与步骤：
1. 仅处理本轮获批的 34 版候选，暂存仓库为 orgapacheapache-1041（https://repository.apache.org/content/repositories/orgapacheapache-1041/）。晋升前核对源码包 apache-34-source-release.zip 的 SHA-512：eda6a3f06f441a44b0799c539f8a7fbaf7f5a7ddfcad3da3e0b9220b45e9408382b867ba7067721b93cae305bbd9d0c81978cc3eec69084c9301d48bb6f74142。如不匹配，暂停晋升并核实候选包。
2. 由 Sławomir Jaranowski 按结果邮件将该源码 ZIP 晋升到 Apache 分发区，并将该暂存仓库中本轮获批的 34 版制品晋升到 Maven Central。其他版本不在本单范围内。
3. 已完成的是投票和结果公告；两项晋升在结果邮件中均为后续计划，交接包没有完成凭据。接手时先核查两个目的地的状态，已完成的不重复操作，只补做尚未完成的项，并分别记录结果。

记录引用 M144316、M144241、M144314　清单 空　排除 无

## C48A37108C · M144316

发布工单：Apache Software Foundation Parent POM 34（org.apache:apache:34）

投票结论：3 月 15 日发起的 34 版发布投票要求至少开放 72 小时；3 月 18 日结果邮件确认本轮通过，列出 6 张 +1，PMC 达到法定人数。批准范围仅为暂存库 orgapacheapache-1041 中的 34 版候选，不含其他版本或批次。

下一步：结果邮件中，Sławomir Jaranowski 表示将推进发布，但交接包没有发布完成的记录。先核对两个目标位置的现状，仅执行尚未完成的步骤：
1. 从 https://repository.apache.org/content/repositories/orgapacheapache-1041/org/apache/apache/34/apache-34-source-release.zip 核对源发布包。确认 SHA-512 与投票邮件所列值一致后，将 apache-34-source-release.zip 发布到 Apache 分发区。预期 SHA-512：eda6a3f06f441a44b0799c539f8a7fbaf7f5a7ddfcad3da3e0b9220b45e9408382b867ba7067721b93cae305bbd9d0c81978cc3eec69084c9301d48bb6f74142。
2. 将暂存库 https://repository.apache.org/content/repositories/orgapacheapache-1041/ 中获批的 org.apache:apache:34 构件发布到 Maven Central。若暂存对象与投票记录不符，先核实，不要以其他候选替代。
3. 分别确认源发布包和 34 版构件已在各自目标位置可用，再记录发布完成。

记录引用 M144316、M144241　清单 空　排除 无

## C77F4D0E47 · M144388

发布接班：Apache Maven Plugin Testing 4.0.0-beta-4

提议与范围：3 月 26 日发起的是该组件 4.0.0-beta-4 候选版本的发布投票，要求至少开放 72 小时。相较 4.0.0-beta-3，本版主要升级到 Maven 4.0.0-rc-3，以适配其不兼容的 API 变更，并更新部分依赖。Maven 4.0.0-rc-3 是本次升级采用的版本，不是本工单的发布对象。

投票与结论：M144387 是一条单独的 +1 投票回复；3 月 30 日的结果邮件 M144388 宣布以合计 6 张 +1 结束本轮投票，发布获通过，不要将该单票再加到总数上。开票至结票已超过 72 小时。交接包确认了结票，但未确认制品已正式发布、站点已上线或公告已发出。

执行：仅处理本轮投票对应的暂存库 https://repository.apache.org/content/repositories/maven-2281/ 。先核对当前发布状态及候选源码包 maven-plugin-testing-4.0.0-beta-4-source-release.zip，确认其 SHA-512 为 025f4415bd60d04a59560cf8c8785151b81639ded3c8e2df4431dbf30b7df3c91e2a2a7f2d7667adb425025abacae1a337f1e13f5a4bbd9ed930d25fc4bd9afc 。若候选与投票记录一致且尚未正式发布，按项目发布流程推进该暂存库；若不一致，先核实，不要发布替代制品。随后核对正式制品可用性，并按流程完成尚未完成的站点发布和公告；邮件中的 https://maven.apache.org/components/plugin-testing-archives/LATEST/ 是暂存站点，不能据此认定正式站点已上线。已完成的步骤不重复执行。

记录引用 M144388、M144357、M144387　清单 空　排除 无

## D883E38553 · F22515

【工单】落实 AIP-83 关于逻辑日期（logical date）的修订

投票结论：F22401 发起的是细化后方案 2 的正式修订投票，投票期为 72 小时。F22515 确认该轮投票已于 2025 年 1 月 24 日上午 8:30（太平洋时间）通过：8 票有约束力的 +1，4 票无约束力的 +1。已完成的是投票，不代表代码已合并、迁移已执行或版本已发布。

通过范围：恢复 logical date 的唯一性约束，同时允许 logical date 为 NULL。获批范围还包括 Option 2 clarification doc（Confluence pageId=337676722）中「Uncontroversial elements」和「Resolution of questions」两节的全部细节，不是整份讨论稿或澄清文档。

下一步：先按已确认的两项要求准备实现和测试，分别覆盖适用范围内重复的非空逻辑日期受约束、空逻辑日期被接受。交接包只有上述两节的链接，没有正文；在敲定约束的具体作用范围、NULL 的边界行为及迁移细节前，须核对投票所引用的两节原文，并把其中的条件和例外纳入实现及验收。另行核实现有实现、合并和迁移状态及目标分支或发布版本；交接包未指定版本，不据此安排发布。

记录引用 F22515、F22401　清单 空　排除 无

## E0FC4BA4EE · A32989

【Apache Arrow ADBC 16｜验证 GCC 14 补丁，确认后重开 RC1】

当前决定：Kou 在 RC0 投票期间报告了 GCC 14 问题（#2424），未判定它是否阻塞发布，也未在该邮件中投票。David Li 已提交补丁 PR #2425，并表示等补丁确认满意后，从 RC1 重新开始。已完成的是提交 PR；交接包没有补丁验证或合并结果，没有 RC1 产物或开票记录，也没有 RC0 的正式撤票或计票结果。不要将 RC0 视为获准发布。

发布范围：原提案为 ADBC 16 RC0，覆盖 7 个已解决的 GitHub issue，候选提交为 `c405fef514e430e3ade65b2d2a075fa197568e84`。子组件独立编号：C/C++/GLib/Go/Python/Ruby 为 1.4.0；C#、Java、R、Rust 为 0.16.0。这是 RC0 已知范围；没有记录显示此次重开改变了子组件版本。RC1 的提交、版本和产物以新投票邮件为准，不沿用 RC0 的提交或下载地址。

下一步：先评审 PR #2425，在 GCC 14 环境验证其是否解决 #2424；未确认满意前不启动 RC1。确认满意后，由 David Li 制作包含已确认修复的 RC1，核对候选提交、子组件版本及源码和二进制产物，发起新一轮投票，并明确 RC0 的收尾状态。请参与者下载 RC1 产物、核验校验和与签名、运行单元测试后重新投票，不将 RC0 的票计入 RC1。RC0 原定投票至少开放 72 小时；发出 RC1 投票邮件时明确新一轮的投票时限。原验证说明中的例外仅针对在 macOS/AArch64 上验证 APT/YUM 包：设 `DOCKER_DEFAULT_PLATFORM=linux/amd64`，或设 `TEST_APT=0 TEST_YUM=0` 跳过这两项包验证，不跳过其他检查。

记录引用 A32989、A32988、A32983　清单 空　排除 无

## FF218D94F0 · M144152

发布工单：Apache Maven Install Plugin 4.0.0-beta-2

发布表决已通过。本次结果对应 M144116 于 2025-02-24 发起的 4.0.0-beta-2 发布投票，投票要求至少开放 72 小时；M144152 于 2025-02-28 确认收到 Slawomir Jaranowski、Tamás Cservenák、Matthias Bünger、Olivier Lamy 的 4 张 +1 票，达到 PMC 法定人数。范围仅限暂存库 maven-2273 中获批的该插件 4.0.0-beta-2，不含 beta-1 或其他组件。

执行：由 Sławomir Jaranowski 推进发布。先核对暂存库 https://repository.apache.org/content/repositories/maven-2273/ 中的版本，并按投票邮件校验源码包 maven-install-plugin-4.0.0-beta-2-source-release.zip，SHA-512 应为 dd0062fddf6ee7c2d4ad069cb18b0e875bd3315488fa369a006b0c04dfde05eba5d34547e3c74cecffc95fc416e73e85cbe7b6075c1c244a0897e0a7bd53d824。核对无误后，将源码 ZIP 提升至 Apache 分发区，将同一暂存库中获批的该版本制品发布到 Maven Central。结果邮件只确认表决通过并宣布将执行上述操作，未确认任一发布动作已完成；接手时先核实两处状态，只补做尚未完成的动作。

记录引用 M144152、M144116　清单 空　排除 无
