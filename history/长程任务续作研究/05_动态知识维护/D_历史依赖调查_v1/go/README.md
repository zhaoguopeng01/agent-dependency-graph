# Go 提案周会中，哪些旧信息仍影响交付？

**有可核验的跨期需求。证据最强的场景是取回原清单、应用后来修正、排除旧版本。** 2024 年 7 月两个连续评审期共接受 10 项。以还原批准范围为任务，单看议程标题 10 项都缺参数。加入当期正式通知后 8 项已足够，另 2 项必须读取更早的首帖。上期单独补齐 0 项。这两条通知都给了直达链接，提供按需查阅能力可以直接解决取回问题。现有材料无法证明长期记忆模块优于沿链接检索。

在 10 项中，8 项另有可核实的合入提交，其中 7 项当期足够、1 项需要更早材料。2 项在观察窗内未核得对应提交，留在分母。**审批范围、代码合入和正式发行是三种不同结果。** 这里没有跑模型，也没有测试项目代码。

## 全年分母与取样

[Go 评审流程](https://github.com/golang/proposal#proposal-review)规定，项目组在公开 issue 讨论后推进评审。以 [#33502](https://github.com/golang/go/issues/33502) 自 2019 年起至 2024 年底的 240 条公开评论为底稿，收录 2024 年[首期](https://github.com/golang/go/issues/33502#issuecomment-1885809047)至[末期](https://github.com/golang/go/issues/33502#issuecomment-2555779986)全部 40 份有日期纪要和 3 条通知。表内会议日取正文，所有发布时点用 UTC。按实际会议相邻关系计算上期，休会不补空周。按 2024 年纪要的一级提案条目统计，排除 247 条明确列作非提案的讨论，保留 8 个附有两条处理备注的提案期次，每个仍只计一次。

| 分析单位 | 观察结果 | 能支持的判断 |
| --- | --- | --- |
| 1,379 个会议 × 提案，233 个不同编号 | Active 895，Hold 91，倾向接受 151，倾向否决 37，接受 151，否决 54 | 包括仍在排队、等待和未处理的提案 |
| 往期同一编号的可见性 | 上期出现 1,120（81.2%），仅更早出现 64（4.6%），首次观察 195（14.1%） | 只表示进入过纪要。此前未出现也可能早有 issue |
| 跨期重复 | 523 行状态与备注相同，453 条 Active 仅记讨论继续 | [主持人说明](https://github.com/golang/go/issues/61417#issuecomment-2165620282)确认，仍在讨论不代表会中真的审议了该项 |
| 接受或否决共 205 行、203 个编号 | 有 182 行（88.8%）紧接相应倾向，含 2023 年最后一期 | 单凭流程即可猜中许多状态。此处限定已知进入决定栏，不能解读为全部议程的预测准确率 |
| 接受 151 行、149 个编号 | 同期匹配 149 条接受通知，涉及 148 个编号 | [#62446 跨年重登](https://github.com/golang/go/issues/33502#issuecomment-1865453780)与 [#65238 修正签名](https://github.com/golang/go/issues/33502#issuecomment-2023609956)没有新模板通知。#54670 有两次不同接受 |

评审日历〔原档〕 · 全部提案期次〔原档〕 · 状态流转〔原档〕 · 例外〔原档〕 · 被排除的讨论〔原档〕

早年纪要格式曾变，同日多帖及日期重用按发布顺序保留。早年只取一级提案编号作为回看线索。未把备注内的交叉引用、已删除的材料、会议之外的讨论算入可见性。状态流转以当期出现的条目为分母，缺席不等于撤销。[#61417 曾被漏记](https://github.com/golang/go/issues/33502#issuecomment-1935123684)，说明缺席有多种可能。按编号汇总时保留全部事件，不把进入接受栏视为永久终态。

## 全年正式通知有多少重复与引用

这是在[冻结方案](PROTOCOL.md)之外追加的结构统计。用同一提案、距离纪要发布不超过 24 小时的固定格式接受通知做唯一匹配。比较上期时要求上期状态为 Likely Accept，且同样能在发布时刻前后 24 小时内找到对应通知。去掉固定开头、签名，统一换行并去首尾空白。

- 在 142 对可比正文中，140 对相同（98.6%），另两对分别为 [#67057 改措辞](https://github.com/golang/go/issues/67057#issuecomment-2261204789)与 [#49580 删去括号感叹](https://github.com/golang/go/issues/49580#issuecomment-2448243225)。其余 9 条接受行没有这样的成对通知。相同正文中有 39 对重复了同一外指说明。
- 149 条同期接受通知中，109 条没有指向本提案旧材料的指定格式，40 条有指向（26.8%）。其中 33 条主要给链接，3 条给链接并补充或覆盖要求，2 条点明功能后链接详情，2 条用文字指向首帖。无同提案指针的通知也可能引用其他提案或缺细节。
- 40 个目标中，2 个首发于上期，38 个首发于更早时期。上期截止取该期正式通知时间，缺失时用上期纪要发布时间。上期起点取再上一期纪要发布时间。按目标首次发布时间计，不把最后修改时间当成首次出现。20 个目标评论中 1 个在接受后又被编辑。20 个首帖中 3 个另有创建事件快照。其余首帖没有逐一复原当时版本。年度数字衡量文档形式和时间，不能当作提案人阅读过哪些材料或必须回看的占比。

151 条逐行匹配〔原档〕 · 40 个指向与时间边界〔原档〕 · 结构统计〔原档〕

## 从审批跟到实际代码

用 [Go 1.23.0](https://github.com/golang/go/blob/go1.23.0/api/go1.23.txt)、[1.24.0](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt) 和补充观察的 [1.25.0](https://github.com/golang/go/blob/go1.25.0/api/go1.25.txt) 标签内完整文件。只匹配声明行末的提案编号，按[官方发行日](https://go.dev/doc/devel/release)严格晚于纪要公开日筛选。逐期表按各期计算，去重表保留当年最后一次接受。492 行中 316 行匹配，没有匹配到早于接受记录发布或与其同日的声明。

| 发行窗口 | 首发清单匹配的不同提案 | 匹配声明行 |
| --- | ---: | ---: |
| 1.23.0，2024-08-13 | 26 | 74 |
| 1.24.0，2025-02-11 | 28 | 222 |
| 两版合计 | 54 / 149（36.2%） | 296 |
| 1.25.0，2025-08-12，仅作延长观察 | 4，新增 3 | 20 |
| 三版合计 | 57 / 149（38.3%） | 316 |

主窗口的 54 个编号中，39 个末次接受通知无同提案指针、1 个指向上期、13 个指向更早材料、1 个是未另发通知的签名修订。主窗口另外 95 个编号全部保留，涉及扩展仓、工具、行为修改和不等长随访。清单覆盖率不能当成交付率，一行也不能证明整体范围落地。

接受期次与发布对照〔原档〕 · 去重后的 149 个编号〔原档〕 · 逐行声明与固定版本链接〔原档〕

## 七月连续核读

[7 月 24 日会议](https://github.com/golang/go/issues/33502#issuecomment-2249960397)的四项审批于 25 日公布，上一会议是 6 月 26 日，中间有[休会说明](https://github.com/golang/go/issues/33502#issuecomment-2221876749)。[7 月 31 日会议](https://github.com/golang/go/issues/33502#issuecomment-2261234010)有六项。按当时正式批准的字段、签名、行为限制或例外还原交接内容。标题另作简略材料对照，纪要形成晚于正式通知，未将其当作提前预测的输入。

当期先给同一提案从上期正式通知之后直到本期正式接受说明的评论。上期窗口再向前延至前两期纪要发出后。原样重述算本期可用，只有链接时，正文按目标首次可见时间归期。核读逐项指定关键参数与证据，程序复核文字、时序、指向和后续声明。193 条截至各自接受时点的公开评论有时间索引，其中 2 个需回看原帖的提案在当期和上期各只有一条指针通知。

| 提案 | 最小材料与关键取舍 | 后续可核查结果 |
| --- | --- | --- |
| [#32936](https://github.com/golang/go/issues/32936#issuecomment-2249883896) | 当期给出握手时填写的扩展字段及类型 | [1.24 的 Extensions](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt#L82) |
| [#61777](https://github.com/golang/go/issues/61777#issuecomment-2249884013) | 当期给出每次写入后延长超时的规则 | [扩展仓增加写超时字段](https://github.com/golang/net/commit/541dbe58b6bc869fc1c7de361846682a34365325) |
| [#67812](https://github.com/golang/go/issues/67812#issuecomment-2249884125) | 当期重述两个超时字段及不同零值 | [扩展仓增加两个字段](https://github.com/golang/net/commit/4790dc7047441aed4889873cdd30e1e6adf49735) |
| [#67795](https://github.com/golang/go/issues/67795#issuecomment-2249884245) | 当期列出两个遍历接口及约束 | [工具仓合入两个声明](https://github.com/golang/tools/commit/a7552bcbbe800a534d729c30e6dc933bff9b0074) |
| [#67057](https://github.com/golang/go/issues/67057#issuecomment-2261204789) | 当期限定为无参 Text，定制长度和字符集暂缓 | [1.24 仅列无参函数](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt#L47) |
| [#44506](https://github.com/golang/go/issues/44506#issuecomment-2261204871) | 当期限定为按开关启用，默认启用另议 | 窗内未核得对应合入。开关无需新增公开 API |
| [#67546](https://github.com/golang/go/issues/67546#issuecomment-2261204993) | 当期说明参数顺序与回退规则。后来[实现者发现与早期实现不同](https://github.com/golang/go/issues/67546#issuecomment-2456060255) | [2025-08-11 开发树提交](https://github.com/golang/go/commit/3dbef65bf37f1b7ccd1f884761341a5a15456ffa)，未列入 1.25.0 |
| [#67814](https://github.com/golang/go/issues/67814#issuecomment-2261205100) | 当期已重述新结构，无需沿用早期位掩码 | [1.24 的字段为指针且未列 HTTP3 方法](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt#L155-L178) |
| [#67813](https://github.com/golang/go/issues/67813#issuecomment-2261205204) | 更早首帖有字段表，七月通知覆盖整数类型 | [1.24 匹配 14 行](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt#L162-L177)，部分改名，一项暂缓 |
| [#67819](https://github.com/golang/go/issues/67819#issuecomment-2261205318) | 更早首帖给出 20 个迁移类型和弃用边界 | 扩展仓，窗内未核得迁移提交 |

七月的 8 / 0 / 2 是按已冻结的材料切分得到的单人文档判定，样本小且包含多个协同推进的 HTTP 提案。所选内容在研究者已知部分案例后冻结。8 项有提交的记录中仅 4 项命中主仓首发清单。名称、字段和签名可机械核验，行为和完整度仍需单独测试。观察窗截至 2025 年 8 月 12 日。窗后另有 [#67546 决定回退](https://github.com/golang/go/issues/67546#issuecomment-3643566597)和 [#67819 撤回](https://github.com/golang/go/issues/67819#issuecomment-4683803788)，两者都未改变审批时点的分组。

逐项判定〔原档〕 · 证据正文与时间〔原档〕 · 合入和发行分开核验〔原档〕

## 能改变行动的旧信息

1. **旧清单仍有效，新说明只改其中一项。** [#67813 原帖](https://github.com/golang/go/issues/67813#issue-2333927077)将并发上限写为 uint32，[正式接受说明](https://github.com/golang/go/issues/67813#issuecomment-2261205204)要求改用 int。只跟旧帖会用错类型，只读新通知会缺字段表。原帖指向的 #67811 又被判为 [#61777 的重复提案](https://github.com/golang/go/issues/67811#issuecomment-2161321951)。后续还有[两项改名](https://github.com/golang/go/issues/67813#issuecomment-2311162695)和[一项暂缺的正式说明](https://github.com/golang/go/issues/67813#issuecomment-2529578695)。
2. **上期恰好够用。** 全年两个上期目标都可落实到行动。[#67143 的上期首帖](https://github.com/golang/go/issues/67143#issue-2276112912)列出四个方法，[接受时只给链接](https://github.com/golang/go/issues/67143#issuecomment-2113164017)，[1.23 清单列出四项](https://github.com/golang/go/blob/go1.23.0/api/go1.23.txt#L41-L45)。另一个例子中，[2 月 7 日字段描述](https://github.com/golang/go/issues/53367#issuecomment-1932635714)经 [2 月 14 日的链接](https://github.com/golang/go/issues/53367#issuecomment-1945060864)继续生效，[2 月 22 日提交](https://github.com/golang/tools/commit/fb020a0f68342c7d7e382e3203ded5cb8c6b851e)确实增加了 Kind BlockKind。这两个例子按目标时间筛得，不能并入七月样本。
3. **同样写着接受，范围已经改变。** #54670 在[第一轮](https://github.com/golang/go/issues/54670#issuecomment-2187122376)只批准一个函数，[退回讨论](https://github.com/golang/go/issues/54670#issuecomment-2194662521)后[再次批准两个](https://github.com/golang/go/issues/54670#issuecomment-2274408142)，[发行清单](https://github.com/golang/go/blob/go1.24.0/api/go1.24.txt#L144-L145)确有两项。反过来，#67814 的原始位掩码方案已被七月通知完整替代。只保留旧方案会损害正确性。

**建议把当期完整重述、按链接取回、取回后应用修正分开比较。** 当前项目最应比较的对照是给相同访问权、相同时间截点和预算的直接链接检索。若其已能恢复范围，不能把跨期存在本身算作新增方法的收益。三条带补充或替代文字的通知只构成冲突筛查线索，未穷尽其他版本和隐含分歧，全年真实冲突率仍未知。

补充案例与链接〔原档〕 · [复现与来源说明](REPRODUCE.md)
