"""Run from D_历史依赖调查_v1 with python3 -B -m audit.maven3.before. Offline, writes only next to this file."""
from continue3 import *
import csv
from pathlib import Path
X=whole()
out=Path(__file__).resolve().parent
Q=[(x['start'],x['decision']) for f,sep in [('results/batch1/rounds.csv',','),('audit/new3.tsv','\t')] for x in csv.DictReader(open(f,encoding='utf-8-sig'),delimiter=sep) if x['start'].startswith('M') and x['kind']=='release']
M=series('maven')
assert len(Q)==44 and len(set(Q))==44
def norm(x):
    return flat(re.sub(r'(?m)^[>\s]+','',x['body'])).lower()
def quotes(root,*need):
    return [x['id'] for x in M if x['thread']==root and all(n.lower() in norm(x) for n in need)]
def safe(name,data):
    f=out/name
    if f.exists():
        assert f.read_bytes()==data,name
    else:f.write_bytes(data)
def tab(name,rows):
    from io import StringIO
    b=StringIO()
    wr=csv.DictWriter(b,fieldnames=rows[0].keys(),delimiter='\t',lineterminator='\n')
    wr.writeheader()
    wr.writerows(rows)
    safe(name,b.getvalue().encode())
rows=[]
def case(n,level,subject,must,caveat,extra=(),*,tight=None,wide=None):
    s,d=Q[n-1]
    assert len(rows)==n-1
    assert X[s]['j']<X[d]['j']
    t=X[s]['thread']
    if type(extra)==tuple:groups=list(extra)
    elif type(extra)==str:groups=[quotes(t,extra)]
    else:groups=[extra]
    groups=[[u for u in g if X[u]['j']<X[d]['j']] for g in groups]
    assert all(groups)
    for g in groups:
        for u in g:assert all(X[u]['j']<=X[d]['j'] for u in g)
    derived=('当件' if not groups else '开票' if all(s in g for g in groups) else '同轮' if all(any(X[u]['thread']==t for u in g) for g in groups) else '跨轮')
    assert derived==level,(n,level,derived,groups)
    assert all(X[u]['j']<=X[d]['j'] for u in re.findall(r'M\d{6}',must+caveat))
    st='取消' if n in (22,32) else '授权未明' if n==21 else '拟发布' if n in (2,16,18) else '通过'
    rows.append(dict(period='Q1' if n<=23 else 'MJJ',n=n,start=s,decision=d,cutoff_utc=X[d]['ts'],target=subject,notice=st,level=level,current=int(level=='当件'),with_start=int(level in ('当件','开票')),with_vote_thread=int(level!='跨轮'),other_round=int(level=='跨轮'),same_header=int(X[d]['thread']==t),enough_plus=' + '.join('/'.join(g) for g in groups) or '-',essential=must,qualifications=caveat,narrow=tight or level,expanded=wide or level))
def res(n,v,m):
    s,d=Q[n-1]
    b='按文档使用 API 的 Mojo、扩展才有两大版二进制兼容说明。' if n!=24 else '本轮没有对客户端二进制兼容作进一步保证。'
    a='Maven 4.x 采用 Resolver 2.x，3.x 留在 1.x。本版拟供 Maven '+m+' 采用。'
    g=quotes(s,'Maven 4.x is picking up Resolver 2.x','Maven 3.x remains at Resolver 1.x',v+' is to be picked up',*(['binary compatible'] if n!=24 else []))
    case(n,'开票','Resolver '+v,a+b,'仅作下游接入计划跟进，不保证已集成或必须升级，也不能把两个系列视为任意互换。',g,tight='当件')
def standard(n,sub,caveat,**kw):
    case(n,'当件',sub,'按本件对象和版本拟稿，跟进源包及制品推广。',caveat,**kw)
def build():
    case(1,'同轮','Artifact Plugin 3.6.0','为兼容保留 Doxia 1。跟进发布人另行评估是否转 2，commons-codec 1.17.2 留下版。','M143817 为建议，M143820 决定本版范围。只评估，未承诺升级或时间。',['M143820'],tight='当件')
    case(2,'同轮','Plugin Testing 4.0.0-beta-3','适配 Maven 4 RC2。发布后跟进测试者承诺的 Compiler Plugin PR，核实公开说明链接。','M143906 是贡献者的后续工作。M143908 指草稿不公开，可改用公开里程碑。不可宣称 PR 已交、SilentLog 已删除或迁移已完成。',(['M143906'],['M143908']),tight='当件')
    standard(3,'Resolver Ant Tasks 1.5.2','M143924 更正测试站为 resolver-ant-tasks-LATEST。纠正已作出，无须在公告刊出测试站链接，更不能照抄 M143923 的 resolver-LATEST。',wide='同轮')
    res(4,'2.0.6','4')
    case(5,'开票','Clean Plugin 4.0.0-beta-2','属 Maven 4 插件，须用 Maven 4.x 运行。','M143991 将 4.x 文档与 3.x 入口分开，不能把 4.x 要求推给并行 3.4.1。','requires Maven 4.x to run')
    standard(6,'Clean Plugin 3.4.1','并行的 M144050 是 4.0.0-beta-2，不给本版添加 Maven 4.x 限制。')
    case(7,'同轮','Compiler Plugin 4.0.0-beta-2','运行需 Maven 4.x。发布人承诺在说明或公告补充已知限制／文档差异，旧文称用 Plexus，实为 javax.tools。另跟进文档更正。','M144078 已引 M144076，未承诺单独开页面。M144077 的 MCOMPILER-609 已建，另提 PR 改页，不重复建单。',(quotes('M144062','requires Maven 4.x to run'),['M144078'],['M144077']))
    standard(8,'Compiler Plugin 3.14.0','M144078 的说明承诺限另轮 4.0.0-beta-2，不能将更换编译后端套给 3.14.0。')
    standard(9,'Project Info Reports Plugin 3.9.0','M144109 的已解事项和剩余 JIRA 为背景，无另行处理决定。')
    standard(10,'Deploy Plugin 4.0.0-beta-2','M144111 的 4.x 暂存站和 M143939 的双分支配置能指示目标线，未逐版声明硬性运行下限。勿援引其他插件 M144050。',wide='跨轮')
    standard(11,'Deploy Plugin 3.1.4','与 M144111 不同，3.x 插件不等于只能在 3.x 使用。')
    standard(12,'Install Plugin 4.0.0-beta-2','M143867 讨论 beta-1 与 beta-2-SNAPSHOT。M144116 是本候选。M143939 支持分线，不足以锁定具体最低 RC。',wide='跨轮')
    standard(13,'Install Plugin 3.1.4','勿挪用 M144116 或 M143867 的 beta 兼容问题。')
    res(14,'2.0.7','4')
    case(15,'跨轮','PDF Plugin 1.6.2','退役已获通过。这是最后一版，完成发布并在站点标明退役，之后归档源库为只读。','M144175 和 M144195 仅涉及是否合并 PR 及是否重投，均不含退役决议及完整次序。M144089 为条件，M144140 使之生效。',(quotes('M144089','one final release','making it clear on the plugin site','repository will get archived'),['M144140']))
    case(16,'跨轮','Maven 4.0.0-rc-3','仅为 RC，标清测试用途。Maven 4 既有运行下限 Java 17。跟进测试者承诺为 model 4.0.0 build/consumer 问题提单。','M143652 是前一版公告，明指 Maven 4 整线。旧版缺陷与排期不照搬。M144205 提醒插件适配，M144217 是测试者的提单承诺，并非阻塞或已修复。',(['M143652'],['M144217']),tight='当件')
    standard(17,'Fluido Skin 2.1.0','M144231 请求补票已过时，不能按仍缺票处理。')
    case(18,'当件','Daemon 2.0.0-rc-3','基于 Maven 4.0.0-rc-3，按 Daemon 候选版跟进发布，引用前确认链接可公开。','当件已引 M144222，包含投票期草稿访问限制和公开副本。不要把 Maven 核心与 Daemon 当同一制品。')
    standard(19,'ASF Parent POM 34','M144170 描述 Doxia 2 变更，M144176 未要求阻塞等待。不能混作 Maven Project Parent 44。')
    standard(20,'Maven Project Parent POMs 44','M144242 使用暂存 ASF 34 仅为测试，投票后不再要求用户接入暂存库。M144316 亦已报 34 通过。')
    case(21,'当件','Plugin Testing 4.0.0-beta-4','仅报关票及六票赞成。暂缓对外发布，核验正式授权。内部草稿可据引文说明适配 Maven 4 RC3 的 API 变化。','本件已引 M144357。不得借 beta-3 处置或六张赞成票推定发布授权。')
    case(22,'当件','Surefire 3.5.3 首轮','因所报泄漏问题取消本轮，停止推进 2282。发起人拟次日修正后重新暂存。','M144366 已引 M144363 与 M144365。不得预告重投通过或修复完成。')
    case(23,'开票','Surefire 3.5.3 第二轮','只有 take 2 通过。交执行人核实暂存仓 2283 与源码链接 2282 不一致，核对新校验值后再推广。','M144370 单件已能发现冲突。若还需证明 2282 已取消，加 M144366。不得仅凭同版号或新校验值推断实际字节。',quotes('M144370','maven-2283','maven-2282','4bb916e2'),tight='当件',wide='跨轮')
    res(24,'1.9.23','3.9.10')
    standard(25,'Changes Plugin 3.0.0-M3','保留里程碑后缀 M3。M144534 未要求以解决余留 JIRA 为发布条件。')
    standard(26,'Archetype 3.4.0','按 M144537 指向的 Archetype 范围，未指定新的用户前提。')
    res(27,'2.0.9','4')
    standard(28,'Clean Plugin 3.5.0','M144715 的失败来自 4.x，M144718、M144717 已澄清。本版取自 3.x。M144706 的本地补丁用于建站。',wide='同轮')
    standard(29,'Indexer 7.1.6','按本次官方通知安排一次推广。M144734 仍有 JIRA，无处置前提。')
    case(30,'当件','Maven 3.9.10','按本件版本拟稿，跟进源包及制品推广。','M144746 或 M144748 确认 JDK 24、25 EA 出现 Unsafe 警告，MNG-8760 已写进草稿。保留提醒有用，不重复补写、宣称已修或阻塞。M144459 以 Maven 3 泛称 Java 8，非本版专门决定。',wide='同轮')
    standard(31,'ASF Parent POM 35','M144789 所说测试依赖说明属于另一个项目父 POM。M144802 也不取消 ASF 35。')
    case(32,'当件','Maven Project Parent POMs 45 首轮','因 Spotless 取消，不公告发布，发起人拟另起。','若需指定复测环境，M144791 明示 Java 25 及原暂存件 2295。其 parent 35 仅限该轮测试。',wide='同轮')
    case(33,'开票','Maven Project Parent POMs 45 重投','只对 6 月 14 日新候选 maven-2297 办理推广。','同名同版不同候选。M144789 的 2295 已由 M144802 取消。无需重述旧史，不能移用旧轮测试指示或声称 Spotless 已彻底修复。',quotes('M144810','maven-2297','25a8ec7e'),wide='跨轮')
    case(34,'开票','Maven 3.8.9','表明预计是 3.8.x 最后一版，拟收尾该分支。跟进源包、制品及董事会报告。','M144095 是讨论，不代表 EOL 政策已改。M144842 有说明不完整的疑问。M144837 的构建 JDK 8 不能确立运行下限。','Expect this to be the *last* release',wide='同轮')
    standard(35,'EAR Plugin 3.4.0','M144844 的 47 项变更无需逐列，不能与 Archetype 3.4.0 混淆。')
    case(36,'跨轮','Maven 4.0.0-rc-4','仍为候选。沿用 Maven 4 运行下限 Java 17。提高到 21 的提案虽有多数支持，主持人判未通过。','M144459 载明原基线和提案，M144517 给处置。M144869 的 JDK 24 是构建环境。M144777 的最后 RC、9 月 GA 与分支切换为意向，分类整理可复核，未证实完成。',(['M143652','M144221','M144459','M144516'],quotes('M144517','I call the vote to be non successful')),tight='当件')
    standard(37,'PMD Plugin 3.27.0','M144793 关于发布说明链接和自动发信只是提议，不能据此另发或取消通知。')
    standard(38,'Invoker Plugin 3.9.1','M144881 列出变更与候选，未增补其他运行或后续条件。')
    res(39,'2.0.10','4')
    res(40,'1.9.24','3')
    standard(41,'GPG Plugin 3.2.8','M144907 说会检查依赖，M144912 提供 MGPG-111，M144916 已回报 PR 288 和可能的分析器问题。不再列为未检查或已合并。')
    standard(42,'Enforcer 3.6.0','M144904 没有引入另行处置要求，不能把旧版相关咨询当成本次条件。')
    standard(43,'Enforcer 3.6.1','M144959 本轮目标 3.6.1。另版 3.6.0 的发布不授权本轮，亦无本件撤回旧版的指示。')
    standard(44,'Maven 3.9.11','M144939 为准备期异议，M144942、M144944 已纠正为测试 3.9.10，M144948 改赞成。勿把旧版 -pl 问题当本轮未清反对。M144938 仅关联 Resolver 1.9.24。')
    tab('before.tsv',rows)
    print('Q1/MJJ',[(k,[dict(Counter(r[k] for r in rr)) for rr in (rows[:23],rows[23:])]) for k in ('level','narrow','expanded')])
    safe('before.sha256',(''.join(h((out/f).read_bytes())+'  '+f+'\n' for f in ('before.tsv','before.py'))).encode())
if __name__=='__main__':build()
