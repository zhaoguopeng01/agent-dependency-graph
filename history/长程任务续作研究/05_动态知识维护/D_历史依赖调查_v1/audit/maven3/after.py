"""Compare the fixed review with dev-list messages in the 30 days following each result, without network I/O."""
from .before import *
from datetime import datetime, timedelta
for line in (out/'before.sha256').read_text().splitlines():
    digest,fn=line.split()
    assert h((out/fn).read_bytes())==digest
review=list(csv.DictReader((out/'before.tsv').open(),delimiter='\t'))
obs=[]
def after(n,w,note,related=()):
    r=review[n-1]
    d=X[r['decision']]
    a=X['M'+str(w)] if w else None
    def gap(x):return datetime.fromisoformat(x['ts'])-datetime.fromisoformat(d['ts'])
    for x in ([a] if a else [])+[X['M'+str(i)] for i in related]:
        assert timedelta(0)<gap(x)<=timedelta(days=30)
    if a:
        assert a['subject'].startswith('[ANN]')
        assert re.search(r'\b'+re.escape(re.search(r'[0-9][\w.\-]*',r['target'])[0])+r'\b',a['subject']),a['subject']
    assert n==len(obs)+1
    obs.append(dict(period=r['period'],n=n,start=r['start'],decision=d['id'],target=r['target'],announcement=a['id'] if a else '-',announcement_utc=a['ts'] if a else '-',elapsed_s=int(gap(a).total_seconds()) if a else '-',other_30d=','.join('M'+str(i) for i in related) or '-',observed=note))
after(1,None,'未见该版列表公告或明确的评估结果。M143993 是另一个组件 Resolver，不能凭相同依赖升级串联。')
after(2,None,'未见该版公告。M144062、M144063 是 Compiler 开票，不能据此确认承诺的 PR 已提交。',(144062,144063))
after(3,143953,'确认 Ant Tasks 1.5.2，使用专属公开站点。不是测试站，无法据此核准旧暂存链接。')
after(4,143993,'确认 2.0.6 及两线归属，1.x 仅修错。2.0.7 随后另开、另发，不能保证 2.0.6 仍是下一版核心的最终搭配。',(144132,144167))
after(5,144073,'明示 Maven 4.x 运行要求，指向 4.x 专用文档。')
after(6,144072,'确认 3.4.1 与默认文档入口，未要求运行 Maven 4.x。')
after(7,144087,'明示 Maven 4.x 运行要求，正文未提 Plexus、javax.tools 或 MCOMPILER-609。未检查外链说明，不能判已履约或失约。')
after(8,144088,'确认 Compiler 3.14.0 与默认入口，未附 4.x 运行要求。')
after(9,144142,'确认 Project Info Reports Plugin 3.9.0。')
after(10,144153,'确认 Deploy 4.0.0-beta-2 与 4.x 站点，未明示最低 Maven 版本。')
after(11,144144,'确认 Deploy 3.1.4，使用默认入口。')
after(12,144154,'确认 Install 4.0.0-beta-2 与 4.x 站点，未明示最低 Maven 版本。')
after(13,144147,'确认 Install 3.1.4，使用默认入口。')
after(14,144167,'确认 2.0.7 及两线归属，1.x 仅修错。M144221 同列 MNG-8553 的 2.0.6 和 MNG-8593 的 2.0.7，只证变更记录，不证明打包字节。',(144221,))
after(15,144215,'明确最终版与 MPDF-113，退役完成后将再发通知。无从确认此刻站点、只读归档或另行通知已经完成。')
after(16,144221,'明确 Java 17 运行下限、RC 不宜生产、插件 API 有破坏性变更。不能据此确认测试者的提单状态。')
after(17,144234,'确认 Fluido Skin 2.1.0。')
after(18,144238,'明确二进制基于 Maven 4.0.0-rc-3，公布 Daemon 下载地址。')
after(19,144317,'确认 ASF Parent POM 34，坐标 org.apache / apache。')
after(20,144319,'确认 Maven Parent POMs 44，坐标 org.apache.maven / maven-parent。未要求使用暂存库。')
after(21,None,'未见明确授权或该版公告，不能把缺公告解释成未发布。')
after(22,None,'重投 M144370 改暂存仓与校验值，但源码链接仍指旧仓。M144390 仅宣布第二轮通过，不能用来复活首轮。',(144370,144390))
after(23,None,'未见该版列表公告或 2283/2282 争议的更正。M144393、M144394 属结果后回信，不能证明已取对制品。',(144393,144394))
after(24,None,'未见独立公告。M144767 的 MNG-8716 写明 3.9.10 更新 Resolver 至 1.9.23，可证下游记录。',(144767,))
after(25,144571,'确认 3.0.0-M3。M144594、M144596 随后问答讨论兼容范围，未规定该版专有门槛。',(144594,144596))
after(26,144598,'确认 Archetype Plugin 3.4.0。')
after(27,144606,'确认 2.0.9 及两线归属，1.x 仅修错。未证核心具体采用。')
after(28,144737,'确认 3.5.0，使用默认文档入口，无 4.x 快照门槛。')
after(29,144753,'确认 7.1.6。M144755 及 M144757 补记一票，无第二次发布。',(144755,144757))
after(30,144767,'确认 3.9.10，列出 MNG-8399 的 Unsafe 警告改进及 MNG-8716。不能据此断言 MNG-8760 的剩余警告已经解决。')
after(31,144807,'确认 ASF Parent POM 35。')
after(32,None,'M144810 新候选 2297 替代旧轮，M144850 报通过，M144851 公告版本 45。不能将后者记作首轮发布。',(144810,144850,144851))
after(33,144851,'确认 Parent POMs 45，未列暂存号及校验和，不能验证实际推广字节或 Spotless 修复。')
after(34,144859,'沿用“预计 3.8.x 最后一版”并列六项变更。未证明当时已 EOL 或董事会报告已更新。')
after(35,144873,'确认 EAR Plugin 3.4.0。')
after(36,144892,'明确最后一个计划中的 RC 及测试反馈用途。未写 Java 运行下限、GA 月份或已切分支。M144884 晚于结果 33 秒，不能作当时依据。',(144884,))
after(37,144890,'确认 PMD Plugin 3.27.0。')
after(38,144899,'确认 Invoker Plugin 3.9.1。')
after(39,144920,'确认 2.0.10 及两线归属，1.x 仅修错，不证具体下游版本。')
after(40,144919,'确认 1.9.24 及两线归属，1.x 仅修错。M144938 在 3.9.11 准备串同时列出它，M144984 未逐一列出依赖。',(144938,144984))
after(41,144922,'确认 GPG Plugin 3.2.8，未证 PR 288 合并或所有依赖警告已消除。')
after(42,144924,'确认 Enforcer Plugin 3.6.0。后续 3.6.1 另轮，未见本轮撤回指示。',(144959,144981,144982))
after(43,144982,'确认 Enforcer Plugin 3.6.1。')
after(44,144984,'确认 Maven 3.9.11，正文仅指向变更说明。M145078 随后澄清接近 EOL 的是 3.8 线，3.9 线仍在。',(145075,145078))
assert len(obs)==len(review)==44
anns={q['announcement'] for q in obs if q['announcement']!='-'}
assert len(anns)==37
candidates={x['id'] for x in M if x['subject'].startswith('[ANN]') and ('2025-01-01'<=x['ts']<'2025-04-01' or '2025-05-01'<=x['ts']<'2025-08-01')}
assert candidates-anns=={'M143709','M143710','M143711','M143712'} and anns<=candidates,(candidates-anns,anns-candidates)
tab('after.tsv',obs)
for rr in [obs[:23],obs[23:]]:
    print(rr[0]['period'],len(rr),sum(x['announcement']!='-' for x in rr))
checks={143993:'bugfix only',144073:'requires Maven 4.x',144087:'requires Maven 4.x',144215:'this is the final release',144221:'Maven 4 release requires Java 17',144238:'based on Maven 4.0.0-rc-3',144767:'bump resolver to 1.9.23',144859:'Expect this to be the *last* release',144892:'last planned RC',145078:'Maven 3.9. is not EoL'}
for u,s in checks.items():assert s.lower() in norm(X['M'+str(u)]),u
for u in (143993,144167,144606,144919,144920):
    assert all(t in norm(X['M'+str(u)]) for t in ('bugfix only','resolver 1.x is used in maven 3.x','resolver 2.x is used in maven 4.x'))
print('checked')
