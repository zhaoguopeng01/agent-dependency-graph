"""Replay local 3B action audit. No collection, no calls to a handoff system."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from io import StringIO
import csv
import json
import re
import sys

if not __debug__:
    raise SystemExit('Run without -O')
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from continue3 import whole, T0, T1, T2, STAGE, flat

X = whole()
AUD = ROOT / 'audit'
CUT = datetime.fromisoformat(T2)
DAY30 = timedelta(days=30)


def read(file, sep=','):
    with (AUD / file).open(encoding='utf-8-sig', newline='') as src:
        return list(csv.DictReader(src, delimiter=sep))


def keyed(records):
    out = {r['start']: r for r in records}
    assert len(out) == len(records)
    return out


def at(i):
    return datetime.fromisoformat(X[i]['ts'])


def lag(d, i):
    return (at(i) - at(d)).total_seconds() / 3600


def words(i, *strings, field='top'):
    msg = flat(X[i][field]).lower()
    assert all(s.lower() in msg for s in strings), (i, strings)


def tsv(header, rows):
    buf = StringIO()
    w = csv.writer(buf, delimiter='\t', lineterminator='\n')
    w.writerow(header.split())
    w.writerows(rows)
    return buf.getvalue()


def source(i):
    return f"{X[i]['file']}#{X[i]['line']}"


def write(file, value):
    path = HERE / file
    data = value.encode('utf-8')
    if sys.argv[1:] == ['--check']:
        assert path.read_bytes() == data, file
    elif not sys.argv[1:]:
        path.write_bytes(data)
    else:
        raise SystemExit('Use check.py or check.py --check')


R = keyed(read('new_independent/rounds.csv'))
G = keyed(read('new3.tsv', '\t'))
C = read('new_independent/components.csv')
F = read('new_independent/followups.csv')
assert R.keys() == G.keys() and len(R) == 96
events = defaultdict(list)
for a in F:
    i, d, e = a['start'], a['decision'], a['event']
    assert d == R[i]['decision'] and X[e]['project'] == R[i]['project']
    assert a['utc'] == X[e]['ts'] and abs(float(a['hours_after']) - lag(d, e)) <= .000051
    assert 0 < lag(d, e) <= 720 and at(e) < CUT
    if a['role'] == 'primary':
        assert e == R[i]['witness']
    events[i].append(e)

for i, r in R.items():
    d = r['decision']
    assert T0 <= X[i]['ts'] < T1 and X[i]['ts'] == r['start_utc']
    assert (G[i]['decision'], G[i]['kind'], G[i]['status']) == (
        d, r['kind'], 'open' if d == '-' else r['status'])
    if d != '-':
        assert X[d]['ts'] == r['decision_utc'] and at(i) < at(d) < CUT
    assert set(events[i]) == set(' '.join(r[k] for k in ['witness','followups','reissue']).split())

# Independently recover the provider lists, including a missing trailing slash on the correction.
LINK = re.compile(r'https://pypi\.org/project/apache-airflow-providers-([a-z0-9-]+)/(\d+\.\d+\.\d+(?:rc\d+)?)/?')


def packages(i, field='top'):
    z = X[i][field]
    items = LINK.findall(z)
    assert len(items) == len(dict(items)) == z.count('https://pypi.org/project/apache-airflow-providers-'), i
    return dict(items)


drops = {
    'F23630': ('snowflake and amazon are excluded', {'snowflake', 'amazon'}),
    'F23732': ('cncf.kubernetes has been excluded', {'cncf-kubernetes'}),
    'F24075': ('fab provider is excluded from this wave', {'fab'}),
    'F24338': ('edge3 and amazon providers are excluded', {'edge3', 'amazon'}),
}
batches = sorted([i for i in R if 'Airflow Providers prepared on' in X[i]['subject']], key=at)
assert len(batches) == 11 and set(batches) == {c['start'] for c in C}
recovered, batch_details, package_rows = [], {}, []
for i in batches:
    r = R[i]
    d, a, prev = r['decision'], r['witness'], r['required']
    assert at(i) < at(prev) < at(d) < at(a)
    stamp = X[i]['subject'].split('prepared on ')[1]
    words(d, stamp, 'have been accepted')
    assert stamp in X[a]['subject']
    cand = packages(i)
    assert cand and cand == packages(prev, 'body')
    omit = set()
    if d in drops:
        cue, omit = drops[d]
        words(d, cue)
    else:
        assert not re.search('exclu|omit|except|remov|reject', X[d]['top'], re.I)
    assert omit <= set(cand) and (r['status'] == 'partial') == bool(omit)
    before = packages(a)
    assert set(before) == set(cand) - omit
    after = dict(before)
    fixed = a
    if a == 'F23976':
        words(i, 'FAB provider 2.2.2', 'fab/2.2.0rc1/', 'end on June 03, 2025')
        words(prev, 'FAB provider 2.2.2', 'fab/2.2.0rc1/', field='body')
        fixed = 'F23982'
        assert X[fixed]['thread'] == a and at(a) < at(fixed)
        words(fixed, 'right link')
        after = packages(fixed)
    assert all(re.fullmatch(r'\d+\.\d+\.\d+rc\d+', v) for v in cand.values())
    assert after == {p: v.split('rc')[0] for p,v in cand.items() if p not in omit}
    batch_details[i] = f'{len(cand)} 个候选，保留 {len(after)} 个' + ('，排除 ' + "、".join(sorted(omit)) if omit else '')
    for p,v in cand.items():
        recovered.append((i,d,prev,p,v,str(int(p not in omit)),a,before.get(p,''),fixed,after.get(p,'')))
        package_rows.append((i,d,p,v,a,before.get(p,''),after.get(p,'')))
keys = 'start decision required provider candidate keep announcement version_as_announced confirmed_by confirmed_version'.split()
assert sorted(recovered) == sorted(tuple(c[k] for k in keys) for c in C)
assert len(recovered) == 330 and sum(bool(u[-1]) for u in recovered) == 324
assert [(u[0],u[3]) for u in recovered if u[7] != u[9]] == [('F23910','fab')]
words('F24408', 'not having 9.9.1rc2', '9.10.0rc1', 'merged a feature change')
words('F24659', 'keep the release of the amazon provider')
words('F24660', 'split between amazon provider and the rest', '"-0.5"')
assert packages('F24661')['amazon'] == '9.11.0'
exclusions = []
for i,d,p,v,a,raw,final in package_rows:
    if final:
        continue
    later = [z for z in package_rows if z[2] == p and at(z[0]) > at(d) and 0 < lag(d, z[4]) <= 720]
    assert later and all(z[-1] for z in later)
    j,b,_,candidate,ann,_,version = later[0]
    same = version == v.split('rc')[0]
    assert candidate == (version+'rc2' if same else '9.10.0rc1')
    assert same or (p, v, j) == ('amazon','9.9.1rc1','F24408')
    exclusions.append([p,v,i,d,X[d]['ts'],a,j,X[j]['ts'],candidate,b,X[b]['ts'],ann,X[ann]['ts'],
                       version,round(lag(d,ann),3),'同版改 RC2' if same else '另起新版 RC1',
                       ' '.join(f'{z[4]}={z[-1]}' for z in later[1:])])
assert len(exclusions) == 6 and len({r[0] for r in exclusions}) == 5

# Normalization here is just a cross-check for pairs already reviewed by hand.
def identity(s):
    s = s.lower().replace('k8s','kubernetes').replace('arrow nanoarrow','nanoarrow')
    s = re.sub(r'v(?=\d+\.)', '', s)
    s = re.sub(r'\[.*?\]|\b(?:announcing|version|project|apache|plugin|releases?|released|from .*|based on .*|rc[0-9]+|are released)\b','',s)
    return re.sub(r'\W+', ' ', s).strip()


def announcements(i):
    return [z['id'] for z in X.values() if z['project'] == R[i]['project']
            and re.match(r'^\[ANN(?:OUNCE)?\]',z['subject'],re.I)
            and identity(z['subject']) == identity(X[i]['subject'])
            and 0 < lag(R[i]['decision'],z['id']) <= 720]


for n, msg in enumerate(['F23695','F24002','F24513'],1):
    words(msg, f'apache-airflow-task-sdk/1.0.{n}/', f'apache-airflow/3.0.{n}/')
for i,rc in [('F23762',2),('F23823',3)]:
    words(i, 'first release candidate', f'clients/python/3.0.0rc{rc}/', f'airflow-client/3.0.0rc{rc}/')
words('M144789','maven-2295/')
words('M144810','maven-2297/')
assert X['M144789']['subject'] == X['M144810']['subject']
assert 'maven-229' not in X['M144851']['body']
words('S38645','v0.1.0-rc1','23834134')
words('S38660','v0.1.0-rc2','defb8525','next 72 hours')
words('S38670','vote passed','promote the current release candidate')
words('S38440','tag to be voted on is v3.5.6-rc5','v3.5.6-rc1-bin/','v3.5.6-rc1-docs/')
words('S38444','actually a test and also to release')
words('S38463','3.5.6 (RC1)',field='subject')
words('S38290','not yet been released')
words('S38294','typo is fixed','4.0 (RC4)')
assert X['S38290']['thread'] == X['S38294']['thread'] == 'S38285'
words('F24567','updated constraints and rebuilt reference images','released software is not changed','1.4.0 to 1.4.1')
words('M144767','[MNG-8716] - Bump resolver to 1.9.23')
words('A33908','[ ] Update Python package on conda-forge')
words('A33878','[ ] Update R packages')
words('A33909','R CRAN packages are updated')
words('S38763','more days for the release announcement')
words('S38774','I think I will have to skip')
words('S38785','actively preparing the final releases')
words('S38299','Four SPIPs were recently accepted','Add geospatial types')
words('A33675','created apache/arrow-js','opened a new issue')
words('A33719','created the apache/arrow-swift repository')
words('F24117','PoC','pull/52053')
words('F24411','new PR is now ready','pull/52868')
words('F24260','Lazy consensus has been reached')
words('S38454','new repo is created','apache/spark-connect-rust.git')
words('S38664','opened a new pull request','sjrusso8/spark-connect-rs')
words('S38773','merged PR #1','spark-connect-rust/pull/1')
words('S38354','fix is merged','branch-4.0')
assert at('S38354') < at('S38355') < at('S38356')
words('M144859','Expect this to be the *last*')
words('M144993','the plan is','October 2025','November 2025')
words('S38822','skip the next month')

# These annotations describe the strongest relevant event, not a success score.
special = {
    'M144523': ('下游采用','M144767','Maven 3.9.10 公告列明升级 Resolver 1.9.23，未见 Resolver 自身公告。'),
    'S38645': ('同件重开','S38660','同串从 RC1 23834134 转 RC2 defb8525，改投 72 小时。后件 S38670 才报 RC2 通过。'),
    'S38660': ('未确认发布','','S38670 拟推进正式发布，未见发布完成的公告。'),
    'A33766': ('未确认发布','','A33777 仅补结果题头。'),
    'A33904': ('未确认发布','','拟启动 Go 18.4.0 发布，完成未核到。'),
    'S38734': ('公告推迟','S38763','S38774 报上传问题，S38785 仍称筹备。预览版通过不代表 4.1 正式发布。'),
    'F23919': ('提交评审','F24411','F24117 报 PoC #52053，F24411 就新 PR #52868 征评，未据此判合并。'),
    'F23937': ('合并记录','PR51292','政策 PR 合并。片段只给负责人定义，未核七组均已落实。F24089 另报政策放宽。'),
    'F24040': ('合并记录','PR51728','zh-TW 记录，双重角色账号列于 # 前，两位非提交者在注释内。无法据此认定相同权限。'),
    'F24111': ('转换程序','F24260','F24113 撤销表决，F24115 另启惰性共识，F24260 报达成。未核实施。'),
    'F24387': ('未确认实施','','通过 AIP-67 更新，未核前置条件落实或部署。'),
    'A33569': ('未确认实施','','结果只拟 CI 通过后合并。'),
    'A33606': ('建库报告','A33675','已建 apache/arrow-js 并开导入工单，不能认定迁移完成。'),
    'A33700': ('建库报告','A33719','已建 apache/arrow-swift，迁移和 CI 未据此确认。'),
    'S38239': ('重述采纳','S38299','董事会草稿只复述提案获采纳，未确认两类空间类型已实现。'),
    'S38395': ('建库报告','S38454','报告建库，S38664 开迁移 PR，S38669 留评。S38773 合并通知在窗外。'),
    'S38545': ('未确认实施','','S38618 另报结果，未见低延迟模式已实施的证明。'),
    'S38709': ('启动试行','S38734','开发分支月度预览进入 4.1.0-preview1 投票，S38774 预计跳过下次，不推定永久停办。'),
}
notes = {
    'F23910':'正文称 FAB 2.2.2，唯一候选链接 2.2.0rc1。F23976 沿用候选链接，F23982 改为 2.2.0。',
    'F24295':'原拟均转 RC2，Amazon 后改新版。见 excluded.tsv。',
    'F24627':'Amazon 9.11.0 单独计票仍保留，Edge3 1.1.2rc2 也列入。观察期末右截。',
    'F24551':'F24567 报更新 Standard 1.4.1、约束及镜像，3.0.3 软件未改。',
    'F23603':'正文同时列 Task SDK 1.0.1 的 PyPI 链接。',
    'F23970':'正文同时列 Task SDK 1.0.2 的 PyPI 链接。',
    'F24476':'正文同时列 Task SDK 1.0.3 的 PyPI 及文档链接。F24567 是同一轮后续镜像重建。',
    'F23740':'下一候选题名及链接为 RC2，首段仍写 first。',
    'F23762':'下一候选题名及链接为 RC3，首段仍写 first。',
    'M144734':'M144755 迟到，M144757 补抄并更新名单，未改结论。',
    'M144789':'同名同版换暂存库，2295 取消后重投 2297。',
    'M144810':'公告确认 Parent POMs 45，未写暂存编号，未据此证实二进制来源。',
    'M144812':'公告称预计 3.8.x 最后一版，M144993 下架计划在窗外。',
    'M144857':'4.0.0-rc-4 仍为预发布版。',
    'M144742':'公告同时见证 Resolver 1.9.23 的下游采用，属同一邮件。',
    'A33576':'A33594 列已办与未办事项，先于公告。',
    'A33809':'公告后 A33908 仍列 conda-forge 待办。',
    'A33848':'A33878 仍列 R 包待办，A33909 才报 CRAN 已更新。',
    'S38225':'S38290 指出发布说明问题，S38294 报将 Spark 4.0 支持范围改为 4.0 (RC4)。',
    'S38297':'S38320 决定当件自报合并修复，后另开 RC6。',
    'S38322':'S38354 先报修复并请求验证 branch-4.0，S38355 决定只说下一候选，后另开 RC7。',
    'S38390':'先拟办理，再有发布说明草稿及评审，最终收到公告。',
    'S38440':'开票题名及制品为 RC1，tag 文句写 rc5。S38444 确认实际发版，结果题名 RC1，公告无法核实 tag 映射。',
}
extra = {
    'F23919':'F24195 F24346 F24411', 'F23910':'F23977',
    'S38225':'S38290 S38294','S38395':'S38669', 'S38322':'S38356',
}
late = {'S38395':'S38773','M144812':'M144993','S38734':'S38822','S38660':'S38785'}
external = {}
for pr in json.loads((STAGE / 'airflow_later.json').read_text()):
    key = f"PR{pr['number']}"
    assert pr['merged'] and pr['state'] == 'closed' and len(pr['merge_commit_sha']) == 40
    assert key not in external
    external[key] = pr
assert set(external) == {'PR51728','PR51292'}
assert 'Translation owner' in ' '.join(external['PR51292']['fragment'])
assert 'locales/zh-TW/ @Lee-W @jason810496 # + @RoyLee1224 @guan404ming' in ' '.join(external['PR51728']['fragment'])

table, counts = [], defaultdict(Counter)
for i, r in R.items():
    d, kind, w = r['decision'],r['kind'],r['witness']
    scope = G[i]['scope'] if i != 'F23910' else '6 月 3 日 FAB，候选链接和正文冲突'
    note = notes.get(i, '')
    if i in special:
        category, evidence, note = special[i]
    elif kind == 'award':
        category, evidence, note = ('无结果','','未用个人投票代替结果。') if d == '-' else (
            '仅获奖通知','','未据祝贺或拟刊发推定实际刊登。')
    else:
        assert kind == 'release'
        if r['status'] in ('cancel','replace'):
            category, evidence = '另开候选', w
            assert w in R and w != i and identity(X[w]['subject']) == identity(X[i]['subject'])
            if i != 'M144789':
                rc = lambda msg: [int(n) for n in re.findall(r'rc(\d+)', X[msg]['subject'], re.I)]
                assert rc(i) and rc(w) == [x+1 for x in rc(i)]
        elif r['released_in_decision'] == '1':
            category, evidence = '同件报可用',d
            words(d,'crates.io','dist/release/arrow/')
        else:
            category, evidence = '本轮公告', w
            assert w and re.search('release|availability', X[w]['top'], re.I)
            note = '。'.join(filter(None,[batch_details.get(i),note]))
    if kind == 'release' and r['status'] in ('pass','partial'):
        assert announcements(i) == ([w] if category == '本轮公告' else []), i
    counts[kind][category] += 1
    ids = set(events[i] + extra.get(i,'').split())
    for e in ids:
        assert X[e]['project'] == r['project'] and 0 < lag(d,e) <= 720 and at(e) < CUT
    if i in late:
        assert lag(d,late[i]) > 720 and at(late[i]) < CUT
    when = where = ''
    if evidence in external:
        z = external[evidence]
        words(d,z['url'])
        when = datetime.fromisoformat(z['merged_at'].rstrip('Z'))
        where = z['url'] + '  commit ' + z['merge_commit_sha']
        assert datetime.fromisoformat(z['created_at'].rstrip('Z')) < at(d) < when
    elif evidence:
        assert evidence in ids or d == evidence
        ids.discard(evidence)
        when, where = at(evidence), source(evidence)
    if when:
        assert at(d) <= when <= at(d)+DAY30 and when < CUT
    window = min(CUT,at(d)+DAY30).isoformat() if d != '-' else ''
    table.append([i,d,kind,r['status'],scope,category,evidence,when.isoformat() if when else '',
                  round((when-at(d)).total_seconds()/3600,4) if when else '',where,
                  ' '.join(sorted(ids,key=at)),late.get(i,''),window,note])
assert counts['release'] == Counter({'本轮公告':55,'另开候选':13,'同件重开':1,'同件报可用':6,
                                    '下游采用':1,'公告推迟':1,'未确认发布':3})
assert counts['change'] == Counter({'合并记录':2,'建库报告':3,'提交评审':1,'转换程序':1,'启动试行':1,
                                   '未确认实施':3,'重述采纳':1})
assert counts['award'] == Counter({'无结果':1,'仅获奖通知':3})
right = [r['decision'] for r in R.values() if r['decision']!='-' and at(r['decision'])+DAY30 > CUT]
assert right == ['F24660']
summary = dict(rounds=len(R), decisions=sum(r['decision']!='-' for r in R.values()),
               by_kind=counts, right_censored=right, mail_primary_rounds=sum(bool(r['witness']) for r in R.values()),
               distinct_primary_mails=len({r['witness'] for r in R.values() if r['witness']}),
               provider_rounds=len(batches),provider_rows=len(recovered),provider_names=len({r[3] for r in recovered}),
               kept=sum(bool(r[9]) for r in recovered),initial_final_links=sum(bool(r[7]) and r[7]==r[9] for r in recovered),
               exclusions=len(exclusions),exclusion_names=len({r[0] for r in exclusions}),
               first_later=Counter(r[-2] for r in exclusions))
write('rounds.tsv',tsv('start decision kind status 对象 证据类型 主要证据 时点UTC 距决定小时 原件定位 另见窗内 窗外旁证 观察止UTC 限定', table))
write('excluded.tsv',tsv('包名 原候选 原开票 排除决定 排除时间UTC 当批公告 新开票 开票时间UTC 新候选 通过决定 通过时间UTC 新公告 公告时间UTC 公告版 从排除到公告小时 变化 窗内再见公告', exclusions))
report = json.dumps(summary,ensure_ascii=False,indent=2) + '\n'
write('summary.json',report)
print(report,end='')
