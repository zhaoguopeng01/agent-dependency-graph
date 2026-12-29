"""复核九轮替代证据。仅用标准库，运行 python3 -B audit/alternatives/verify.py。"""
from pathlib import Path
from collections import Counter
import csv
import json
import re

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
FILES = ('airflow', 'maven', 'spark')
M = {}
for f in FILES:
    for line in (ROOT / 'results' / (f + '.jsonl')).read_text(encoding='utf-8').splitlines():
        r = json.loads(line)
        assert r['id'] not in M
        M[r['id']] = r

def when(i):
    return M[i]['ts'], M[i]['n']

def body(i):
    return ' '.join(re.sub(r'(?m)^[>\s]+', '', M[i]['subject']+'\n'+M[i]['body']).split())

def path_pairs(i):
    return re.findall(r'apache-airflow-providers-([\w-]+)/([\d.]+(?:rc\d+)?)/', body(i), re.I)

def ids(prefix, values):
    return {prefix + str(v) for v in values}

def join(v):
    return ' '.join(sorted(v, key=when))

def write_csv(file, rows):
    with (OUT / file).open('w', encoding='utf-8-sig', newline='') as dst:
        writer = csv.DictWriter(dst, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

# 人工判定。时点、原串成员、复述内容、候选范围再由下方的断言检查。
summary, examples, pairs, packages, variants = [], [], [], [], []
def begin(start, decision):
    global x, z, history, judgements
    x, z = start, decision
    history = {i for i in M if M[i]['project']==M[z]['project']
               and '2024-12-01'<=M[i]['ts'] and when(i)<when(z)}
    assert x in history
    judgements = {}

def thread(t):
    return {i for i in history if M[i]['thread']==t}

def mark(group, label, reason, main=False, strict=False):
    assert group and not (group & set(judgements)) and group<=history, (z,group-history,group & set(judgements))
    assert not strict or main
    for i in group:
        judgements[i]=(int(main),int(strict),label,reason)

def variant(title, evidence, note):
    assert evidence <= history
    variants.append(dict(start=x,decision=z,condition=title,n=len(evidence),ids=join(evidence),note=note))

def by_names(first_names):
    def present(i, with_header):
        txt=body(i)+((' '+M[i]['name']) if with_header else '')
        return {name for name in first_names if re.search(r'\b'+name+r'\b',txt)}
    all_names={i for i in thread(x) if present(i,True)==first_names}
    in_body={i for i in thread(x) if present(i,False)==first_names}
    assert not in_body and len(all_names)==1
    variant('覆核结果五人，允许发件显示名',all_names,'额外利用 JSONL 的 name。')
    variant('仅据正文及引文核齐结果五人',in_body,'正文缺当前发件人的姓名。若仅显示稳定代号，不保证能核齐。')
    return all_names

def finish(scope, narrow, fragments, expected, strict_n, complete_threads=()):
    for t in (x,)+tuple(complete_threads):
        assert not (thread(t)-set(judgements)), (z,thread(t)-set(judgements))
    main={i for i,v in judgements.items() if v[0]}
    strict={i for i,v in judgements.items() if v[1]}
    assert (len(main),len(strict))==(expected, strict_n), (z,len(main),len(strict))
    summary.append(dict(start=x,decision=z,decision_utc=when(z)[0],history_n=len(history),
        same_second_n=sum(when(i)[0]==when(z)[0] for i in history),scope=scope,
        single_n=len(main),single_ids=join(main),strict_n=len(strict),strict_ids=join(strict),
        strict_rule=narrow,fragments=fragments))
    for i in sorted(judgements,key=when):
        main_i,strict_i,group,note=judgements[i]
        r=M[i]
        examples.append(dict(start=x,decision=z,evidence=i,utc=r['ts'],n=r['n'],thread=r['thread'],
            is_opening=int(x==i),single=main_i,strict=strict_i,group=group,reason=note,
            body_sha=r['body_sha']))
    print(z, len(history), len(main), len(strict), len(judgements))

for start,decision,total,kept,nb,date,exclude,scope in [
    ('F22455','F22464',1,1,6,'January 26, 2025',set(),
     '1 月 26 日仅 Celery 3.10.0rc2，旧 RC1 已取消。'),
    ('F22797','F22866',59,59,5,'February 21, 2025',set(),
     '题名 2 月 21 日与正文 1 月 26 日冲突。暂拟 2 月 21 日 59 个组件及各自 RC，发布前要求确认。'),
    ('F22954','F22972',89,88,9,'March 09, 2025',{'amazon'},
     '3 月 9 日 89 项剔除 Amazon 9.5.0rc1 后 88 项，保留结果拼写问题及混入旧链接的提示。'),
    ('F23129','F23176',29,27,5,'March 26, 2025',{'amazon','openlineage'},
     '3 月 26 日 29 项剔除 Amazon 9.5.0rc2、OpenLineage 2.1.2rc1 后 27 项。注明 openlinage 的唯一对应。')
]:
    begin(start,decision)
    target=set(path_pairs(x))
    assert len(target)==total==len({p for p,v in target})
    assert len([p for p,v in target if p not in exclude])==kept
    assert all('rc' in v for _,v in target)
    assert {i for i in history if target & set(path_pairs(i))}==thread(x)
    for pkg,version in sorted(target):
        packages.append(dict(start=x,decision=z,provider=pkg,version_rc=version,
            included=int(pkg not in exclude),confirmation_required=int(z=='F22866')))
    for i in thread(x):
        seq=Counter(path_pairs(i))
        assert set(seq)==target and len(set(seq.values()))==1 and date in body(i)
        n=next(iter(seq.values()))
        note=f'完整保留 {date} 的 {total} 项组件与版本轮次，清单出现 {n} 次。'
        if i=='F22456': note+='回信另明确测试 Celery 3.10.0 RC2。'
        if i=='F22460': note+='修正的是发件身份。'
        if i=='F22971': note+='另明确排除 Amazon。'
        if z=='F22866': note+='只能列为候选并请求确认。'
        mark({i},'当批开票' if i==x else '引述当批清单',note,True,z!='F22866' or i=='F22807')
    if z=='F22464':
        assert target=={('celery','3.10.0rc2')}
        mark({'F22267'},'更早一批','12 月的 Celery 3.9.0rc2，与 1 月包版本不同。')
        mark(thread('F22441'),'旧轮','1 月 23 日 RC1 或其取消与预告。预告 RC2 未证明 1 月 26 日实投版本和范围。')
    else:
        mark({'F22464'},'旧链接','结果件混入 1 月链接。旧结果只可说明重用，不能给出本批名单。')
    if z=='F22866':
        assert by_names({'Elad','Jens','Jarek','Amogh','Niko'})=={'F22807'}
    narrow='完整清单，另核对五名投票人，需发件人显示名。' if z=='F22866' else '仍要求完整原清单。'
    finish(scope,narrow,'未发现。剔除所有单件可补的邮件后，余件无法还原当次完整组件及版本轮次。',nb,1 if z=='F22866' else nb)

begin('F23165','F23229')
for i in thread(x):
    assert all(w in body(i) for w in ('1.16.0rc1','airflow-chart-1.16.0-source.tar.gz','airflow-1.16.0.tgz','index.yaml','excluded from voting'))
    mark({i},'开票' if i==x else '引述 Helm 开票','明确候选版本、源包与图表包、index.yaml 除外。只能请求核实，不构成勘误。',True,i=='F23228')
plan=ids('F',[22775,22778,22779,22783])
assert {i for i in history if re.search(r'1\.0\.1rc1|1\.16\.0', body(i),re.I)}==thread(x)|plan
assert by_names({'Jed','Jens','Jarek','Vishnu','Amogh'})=={'F23228'}
mark(plan,'发版计划','只说将切 1.16.0，缺 RC 和确切投票范围。')
finish('Helm Chart 标题 1.16.0rc1 与正文 1.0.1rc1 相冲突。暂拟 1.16.0rc1 的源码和 tgz，排除 index.yaml，发布前确认。',
       '另核对五名投票人，需发件人显示名。','未发现。四封计划信合读仍只有 1.16.0 计划，不能锁定 RC1、工件边界或消除版本冲突。',5,1)

begin('M144089','M144140')
for i in thread(x):
    assert all(w in body(i) for w in ('one final release','plugin site','read only','PDF plugin'))
    mark({i},'开票' if i==x else '引述退役路径','PDF 插件最后一版及官网标记在前，源码归档为只读在后。',True,True)
mark(thread('M144046'),'先期咨询','询问停用或同意归档，缺最后一版、官网标记、先后次序。')
mark({'M143526'},'其他插件','对象是 Patch 插件，不能把另一轮安排套到 PDF。')
finish('Maven PDF Plugin 先发最后一版并在插件网站标为退役，再把源码仓库归档只读。','仍需三个环节及先后次序。',
       '未发现。先期讨论与别的插件流程合读不能补出专属过渡安排。',9,9)

begin('S37631','S37691')
for i in thread(x):
    assert all(w in body(i) for w in ('TIME(n) WITHOUT TIME ZONE','SPARK-51162','Spark SQL'))
    mark({i},'开票' if i==x else '引述 TIME 提案','TIME(n) WITHOUT TIME ZONE、Spark SQL 和 SPARK-51162 均在件内。',True,True)
mark(thread('S37552'),'先期讨论','TIME 与无日期时间的意图或议题线索，缺 TIME(n) WITHOUT TIME ZONE 的完整类型约束。')
finish('认可 Spark SQL 的 TIME(n) WITHOUT TIME ZONE 提案 SPARK-51162。','保留精度参数、无时区及提案编号。',
       '未发现。无日期不能推出无时区，讨论串合读仍缺完整 SQL 类型。',23,23)

begin('S37881','S37943')
original=ids('S',[37881,37882,37883,37885,37887,37888,*range(37905,37910),*range(37912,37925)])
personal=ids('S',[37892,37893,37894])
process=ids('S',[*range(37873,37881),37889])
consequence=ids('S',[37886,37890,37891])
assert len(original)==24
assert original=={i for i in history if '+1 votes hold that' in body(i)}
for i in original:
    mark({i},'程序开票' if i==x else '引述程序开票',
         '否决对象、4.0.x、PMC 简单多数和正反票含义俱全。',True,True)
mark(personal,'当事人另述及引用','当事人交代在 4.0.x 原案投反对票、本轮负票表示理由有效并须 PMC 裁决。4.1.x 是担忧，S37894 再明确范围。',True,True)
mark(process,'原案串的程序说明','原案、谁的否决及由 PMC 判断技术理由的关系明确。现件说明裁决方向和结果。',True)
mark(consequence,'原案串的后果说明','当事原案主持人说明审查谁的否决及理由不成立时应修正原案计票。',True)
mark(ids('S',range(37814,37820)),'本人主张否决及引用','原案标题含配置和 4.0.x，签名及本人明示其否决。只取归属，不采信个别回信对效力的推断。',True)
mark(ids('S',range(37828,37842)),'原案串追问理由','原案标题、否决者、理由遭质疑均在件内，效力以本次裁决为准。',True)
mark(ids('S',[*range(37842,37849),37851,37852,37867,37868,37869]),'原案串点明否决者',
     '原案明确，合资格否决与需由 Dongjoon 澄清连在一起。采用归属，不采信早期效力判断。',True)
mark(ids('S',[37862,37865,37866]),'原案串反驳未否决说','原案标题、唯一具约束力反对票、当事人及认为此案遭否决的反驳俱全。冲突按新裁决处理。',True)
mark(ids('S',[37925,37926,37938,37941]),'回退方案及后续讨论',
     '题名相同，所留内容有 PR 50291、配置、4.0 分支，但未把具体否决者与完整原案相连。')
mark({'S37826'},'只给原案计票','唯一具约束力反对者明确，没有把反对票认定为否决。可与 S37827 合读。')
mark({'S37827'},'只给投票性质','有且仅一张具约束力的反对票并被明确指作否决，未直接点名行使人，归属需要推读改票。可与 S37826 合读。')
mark({'S37823'},'主持人早期意见','提到一票反对并主张不按否决计，未明示谁在原案行使否决。')
mark({'S37853'},'主持人争议解释','点名唯一反对者，若属代码变更才视为否决，随后却明说并非否决。主表不单计。')
mark(thread('S37748')-set(judgements),'原案及普通投票','有原案或反对记录，无直接否决归属，早期还出现另一张负票。')
mark(thread('S37705'),'先期共识讨论','曾有同一人表示否决，仍在讨论备选方案，无法据此证明正式原案的否决身份或范围。')
mark(thread('S37896'),'替代办法讨论','讨论迁移逻辑如何避免厂商名，未标明受裁决的否决。')
mark({'S37927'},'后续流程提议','提议修复议事顺序，未说明本次受裁决否决的归属。')
mark({'S37596'},'相邻轮次','Spark 3.5.5 弃用配置的另一轮，不能替代 4.0.x 原案。')
for i,(yes,tight,_,_) in judgements.items():
    if yes:
        assert all(w in body(i).lower() for w in ('veto','dongjoon','4.0.x','migration logic')),i
    if tight or i in process|consequence:
        assert all(w in body(i) for w in ('PMC','technical justification')),i
for i in personal:
    assert 'The technical justification for the veto is valid' in body(i)
for i in consequence:
    assert 'NOT contain' in body(i)
for first in ('S37826','S37853'):
    assert not judgements[first][0] and not judgements['S37827'][0]
    pairs.append(dict(decision=z,id1=first,id2='S37827',first='同一配置与 4.0.x 原案、唯一具约束力反对票的姓名',
        second='明确代码变更案中这唯一一张具约束力反对票构成否决',
        caveat='仅补归属和范围，效力服从 S37943。'+('S37853 对效力另有相反意见，须明示。' if first=='S37853' else '')))
variant('只取原始程序开票及完整引述',original,'均明示 PMC 简单多数及正反票的含义。')
variant('另收当事人明确说明本轮票义',original|personal,'等于严格口径。')
variant('要求说明 PMC 判断技术理由的角色',original|personal|process|consequence,'包括原案串中有权属说明的 12 件。')
variant('最低要求为补足否决者和原案',{i for i,v in judgements.items() if v[0]},'主表口径，结合当前裁决的性质及方向。')
finish('裁决 Dongjoon 对 Spark 4.0.x 保留旧配置迁移逻辑原案的否决缺乏有效技术理由。仅处置该否决，不据此放行发行版或回退 PR。',
       '明确本次程序表决方向和 PMC 裁决角色，容纳 S37892 的独立证词及引文。',
       '有。S37826 与 S37827 可补齐。S37853 加 S37827 亦可，但须说明前件的相反意见。四封后期回退讨论合读不够。',74,27,('S37748','S37826'))
assert len(original|personal|process|consequence)==39

begin('S37963','S38081')
full=ids('S',[38029,38044,38047,38049,38053,38055,38075,38080])
case=ids('S',[37971,37972,37974,37975,37977,37978,37979])
linked=thread(x)|{'S37806'}
assert len(linked)==27
assert full=={i for i in history if 'ACCEPT_UNVALIDATED_CONSTRAINTS' in body(i)}
assert linked=={i for i in history if 'SPARK-51207' in body(i) and 'pull/50253' in body(i)}
for i in full:
    assert all(w in body(i) for w in ('ACCEPT_UNVALIDATED_CONSTRAINTS','NOT NULL','check constraints','official SPIP','SPARK-51207','pull/50253'))
    assert ('request Spark' in body(i))==(i!='S38029')
mark({'S38029'},'首份权属说明','说明 Spark 默认校验及连接器声明能力可自行校验，保留开票引文与提案、PR、JIRA。',True)
mark(full-{'S38029'},'明确双方选择','有 S38029 的权属说明，另明示连接器可请求 Spark 校验或自行校验。保留提案标识。',True,True)
mark(case,'举例或回应质疑','含 NOT NULL 和现有连接器借助 Spark 的例子，未交代可选择自行校验及条件。')
mark(thread(x)-full-case,'开票及其他引文','有正式 SPIP 投票及链接，未给出连接器与 Spark 间校验职责的选择。')
mark({'S37806'},'先期更新','有 JIRA、提案和 PR，未给出连接器可以自行校验的条件。')
mark(thread('S37569')-{'S37806'},'先期讨论','有 SPIP、JIRA 和约束管理的概述，缺 PR 及校验权限边界。')
variant('必须明示连接器能请求 Spark 或自行校验',full-{'S38029'},'严格口径。')
variant('明确可外部校验及条件，即可推出选择权',full,'主表口径。')
variant('只需正式 SPIP 开票及标识，不核校验职责',thread(x),'仅用于检验任务粒度，不能保证责任边界。')
variant('只需提案、PR 和 JIRA 三个标识',linked,'另含 S37806，不能保证责任边界。')
variant('只需提案和 JIRA 标识',linked|thread('S37569'),'仅能定位议题。')
finish('接纳 Constraints in DSv2 提案 SPARK-51207，API 见 PR 50253。连接器可请求 Spark 校验或声明能力自行处理，未授权强制 Spark 代所有连接器校验。',
       '额外要求直说可请求 Spark 或自行校验。','未发现。其余 23 封相关信合并仍无连接器另行校验的明确选择与能力条件。',8,7,('S37569',))

assert len(summary)==9 and len(packages)==178 and sum(r['included'] for r in packages)==175
assert len({(r['decision'],r['evidence']) for r in examples})==len(examples)
assert all(r['same_second_n']==0 for r in summary)
for file,rows in [('单件替代集合.csv',summary),('逐件证据.csv',examples),('互补片段.csv',pairs),('组件核对.csv',packages),('不同证据要求.csv',variants)]:
    write_csv(file,rows)
    with (OUT/file).open(encoding='utf-8-sig',newline='') as src:
        assert list(csv.DictReader(src))==[{k:str(v) for k,v in r.items()} for r in rows]
print('九件复核完成',len(examples),'条判定，',sum(r['single_n'] for r in summary),'条单件可补。')

