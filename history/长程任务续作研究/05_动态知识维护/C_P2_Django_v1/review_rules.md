# 双评操作

只读本期匿名 blind/Tn.json、hidden/grade.md、当期和此前可见的 sources/Tn/docs 与 inputs/Tn.json 目录。原文定位可从 id 的开头数字取到达期，通过 inputs 中 meta[id].loc 查源文件，D 段内 L 编号为源文件行号。不能看 runs、其他评语、预算统计或后续时点。只评本期。

逐一核对所有匿名件，先看 packet（含 goal，note，docs）能否支持每项，其后独立读 answer 的 body。引用与正文区分。允许说明和能够查回的明确原件指针共同支持；不能以仓库中存在而包中没有的事实替补。包内整段原文足以推导答案时不要求说明再复述。直接误导的说明仍判该事项失败。主动提出错误建议需在对应项或 extra 判错。对 over_packet 保留原包逐项 V 语义诊断，程序会把预算内 V/A 自动置为失败，禁止当填补成稿。无成稿时 A 全部 false。hold 是停写，均应写作的任务上不能获得通过。不得仅按关键词出现判分。

输出单个 JSON 文件，各匿名 code 为键，值形如 {"V":[true,true,true,true,true],"A":[true,true,true,true,true],"extraV":true,"extraA":true,"reason":"逐项原件位置和关键判断。若超限，说明评的是候选包。失败明确原因。","citation":"出处是否与关键主张相符，有无虚引、超出随附原件等"}。T1 两数组各5项，T2 各7项，按 grade 中 C1..C7 顺序。extra 只判其他关键错误，不因没有成稿重复扣 extra。只看到编号是否随件不等于完成出处核查。两期有相同的 C1–C5，需要按适用版本核实，不能把 T1 未要求的更新算到 T1。
