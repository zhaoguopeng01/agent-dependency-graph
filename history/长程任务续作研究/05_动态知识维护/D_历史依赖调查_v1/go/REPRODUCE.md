# 数据来源与重建

运行目录是本说明所在的 go 文件夹。在 macOS 上用 Python 3.10 或更新版本及标准库即可。离线入口不会发出网络请求，也不会执行归档材料中的内容。推荐依次执行以下命令。第一条用内存重建结果并逐字节校验，第二条重新生成 tables 下的 15 份 CSV 和 1 份 JSON，第三条确认重建一致。

```sh
python3 -B build.py --verify
python3 -B build.py --build
python3 -B build.py --verify
```

SHA256SUMS 覆盖当前目录中的源快照、分析代码、说明和产物，自身、.DS_Store 和 Python 缓存除外。重建不会更改清单。程序对各期的一级条目、二级备注、上期关系、日期、原始文本片段、已归档的更正、重复接受、发布清单的 Git 对象标识和统计总数设置了校验条件。失败会报告第一个不匹配处。程序可以复核文本证据和统计运算，不能独立证明单人作出的语义判断正确。

## 数据是怎样取得的

2026 年 12 月 19 日 UTC 通过 GitHub 公开资料和 [GH Archive](https://www.gharchive.org/) 抽取。周会、当时讨论和审批正式通知止于 2024 年 12 月 31 日 UTC。后续观察允许查询已冻结的首发清单和关联提交，延伸至 2025 年 8 月 12 日。README 中提到的两个窗后情况只有来源链接，未回填判定。公开评论可能被删除或事后修订，本次调查仅覆盖抓取时可见的记录。

| 本地文件 | 数据来源和处理 |
| --- | --- |
| minutes.jsonl〔原档〕 | [周会 issue](https://github.com/golang/go/issues/33502) 的公开评论，按发布时间分页至截止点。共 240 条，包括 233 份带日期的记录和 7 条通知或补记。正文中的参与人标识替换为占位符，保留原始正文 SHA-256、链接和修改时间。原有日期重复保留，不按日强行合并 |
| annual_notices.jsonl〔原档〕 | 逐个读取 149 个曾接受的提案评论，选择固定开头的倾向接受与接受通知，保留 2023 年 12 月至 2024 年 12 月的 297 条。仅对同期匹配成功的记录计数。4 条被编辑的正式接受通知另有发布时快照〔原档〕，去格式后的范围文字与现存版本一致 |
| target_dates.json〔原档〕 | 40 个同提案首帖或评论的创建时间。首帖的 issue.updated_at 会随状态等其他活动改变，未将其当成正文修改时间。评论保留更新时点。全文重刊、链接和带修改的链接分开记 |
| july_index.json〔原档〕 与 issues.jsonl〔原档〕 | 七月 10 个提案共 193 条评论截至各自正式接受时点的编号和时间。正文保留正式通知、窗口内插入的评论及用于补充案例的关键记录，名单见 capture.py〔原档〕 中 KEEP。若不需要原文则只保存元数据。其他提案的例证单列 |
| 六月 16 时〔原档〕、六月 17 时〔原档〕、五月 17 时〔原档〕 | 从 3 个小时档流式提取 5 个 IssuesEvent 的 opened 事件，仅保留指定提案正文和溯源信息。#67813 的开帖快照比现存正文多一个标题，字段证据按打开事件核定。#67819 的原始正文与现存正文相同 |
| july_coding.json〔原档〕 | 单人按冻结的目标列出缺失字段、核对短语、覆盖规则和后续观察。短语用于检查所述证据存在。程序先按当期、上期、更早查找，再单独核对提交和发布 |
| editions.json〔原档〕、1.23〔原档〕、1.24〔原档〕、1.25〔原档〕 | GitHub golang/go 的 go1.X.0 标签 api/go1.X.txt 完整文本和对应 Git blob 标识。发布日期来自[官方版本记录](https://go.dev/doc/devel/release)。Go 仓库许可〔原档〕 |
| commits.json〔原档〕 | 在 golang/go、golang/net、golang/tools 以编号与日期找候选，核查提交信息中的 #编号和具体新增声明。只保留 11 个代表性提交的 SHA、时间、来源、相关声明，包括七月 8 项和 3 个补充例子。未核得提交不推出没有实现 |

三个固定版本来自 GitHub 连接器，用公开原始文件逐字节复查。公开 REST 再查 240 条纪要、11 个提交及七月两个链接案例的评论也匹配。一次复查中，最后查询 #67819 首帖元数据时公开 REST 返回 HTTP 403。改由 GitHub 连接器比对该首帖的编号、创建时刻和正文，与原始事件一致。

## 可选联网复核

[recheck_public.py](recheck_public.py) 通过系统 curl 访问固定的 GitHub 公开路径，禁用个人 curl 配置，保持 HTTPS 验证，不读令牌，不改本地快照。以下命令按需分开使用。无身份访问有速率限制，若远端返回错误，离线重建仍可独立运行。重复提案数据见 accepted_ids.csv〔原档〕，可按编号指定复查范围。

```sh
python3 -B recheck_public.py --editions
python3 -B recheck_public.py --commits
python3 -B recheck_public.py --issue 33502
python3 -B recheck_public.py --issue 67813 67819
```

[filter_events.py](filter_events.py) 和 [filter_notice_edits.py](filter_notice_edits.py) 用于复取公开小时档。它们只保留固定编号，命中不完整会终止。联网重取会重写对应源快照，建议在调查目录副本中执行，再与 SHA256SUMS 比较。无需将小时档落盘。

```sh
curl --fail --silent --show-error https://data.gharchive.org/2024-05-02-17.json.gz | python3 -B filter_events.py 2024-05-02-17
curl --fail --silent --show-error https://data.gharchive.org/2024-06-04-16.json.gz | python3 -B filter_events.py 2024-06-04-16
curl --fail --silent --show-error https://data.gharchive.org/2024-06-04-17.json.gz | python3 -B filter_events.py 2024-06-04-17
curl --fail --silent --show-error https://data.gharchive.org/2024-09-18-22.json.gz | python3 -B filter_notice_edits.py
```

## 阅读各表

- minutes_index〔原档〕 是日期、版本、链接索引。calendar_2024〔原档〕 按会议列出分母。proposal_periods〔原档〕 中 prior_status 是上期直接出现的状态，last_seen 是上次出现的日期。observed_in 记录出现位置，空字段表示无已知记录。note_repeated_from_prior 只比较状态和全部处理备注，不要求标题完全相同。
- accepted_periods〔原档〕 以接受期次为单位，accepted_ids〔原档〕 每个提案只留一行。n_123、n_124、n_125_extension 是相应版本中晚于审批公开日的声明数量。primary_hit 表示前两版至少有一条，through_125_hit 加上延长观察。原始行号见 api_matches〔原档〕。
- acceptance_notices〔原档〕 中 no_new_template 表示同期未找到新模板，no_same_issue_pointer 仅表示无指定的同提案指针。same 和 different 比较去掉固定模板的正文，不推断是否语义相同。对 notice_targets〔原档〕 的正文形式按明确指向、带修正、给出功能后指向详情、文字指向首帖四种记录。
- july_scope〔原档〕 中 current 表示当期通知可提供所核对的关键内容，previous 表示还需加上期正文，earlier 表示两期都没有足够正文而须查更早材料。july_evidence〔原档〕 保留角色和时间。july_outcomes〔原档〕 单独核对结果。带 post_acceptance 标记的材料仅供回看后续变化。补充例子在 supplementary_cases〔原档〕，不重复计入七月。

若用于后续模型试验，须按具体任务重新截断数据。审批前决策不能看到当期纪要、正式决定或发布结果。审批后范围还原则可见正式通知。归档目录本身混有事后结果和人工编码，不能直接作为模型输入。
