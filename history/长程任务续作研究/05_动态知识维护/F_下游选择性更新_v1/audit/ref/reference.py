"""Offline reference only. Re-extract package versions from D's original mbox bytes.
No import of a runner, generated answer or model. Use -B and --build only for first generation.
"""
import hashlib, json, re, sys
from collections import Counter
from datetime import datetime
from email import policy
from email.parser import BytesParser
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
D = HERE.parents[2] / 'D_历史依赖调查_v1'
SUMS = {s[66:]:s[:64] for s in (D/'SHA256SUMS').read_text().splitlines()}
sha = lambda b: hashlib.sha256(b).hexdigest()
def read(path):
    b = (D/path).read_bytes()
    assert sha(b)==SUMS[path],path
    return b

# Independent manual recording from the mail. IDs identify D's mbox dev-return numbers.
# start, same-thread exclusion, decision including cancellation, first announcement, names removed.
TABLE = """
22267 - 22284 22285
22298 - 22309 22310
22441 - 22450 -
22455 - 22464 22465
22528 - 22596 22598
22797 - 22866 22868
22954 22971 22972 22973 amazon
23129 - 23176 23177 amazon openlineage
23273 23288 23297 23298 common-messaging fab
23303 - 23336 23337
23349 23362 - - git
23381 - 23387 23388
23454 23474 23480 23481 fab
23482 - 23491 23492
23576 23629 23630 23631 amazon snowflake
23632 - 23682 23683
23700 23731 23732 23733 cncf-kubernetes
23756 - 23786 23787
23910 - 23975 23976
24052 24074 24075 24076 fab
24096 - 24156 24158
24295 24337 24338 24339 amazon edge3
24408 - 24478 24479
24551 - 24563 24564
24627 - 24660 24661
24752 24810 24814 24815 redis standard
24821 - 24886 24887
"""
def ident(s):
    return None if s=='-' else 'F'+s
rows = [(ident(a), ident(b), ident(c), ident(d), left) for a,b,c,d,*left in
        (ln.split() for ln in TABLE.strip().splitlines())]
YANKS = [dict(id='F22365',start='F22267',package='celery',version='3.9.0',followup='F22384')]
conflicts = [
    ('F22365 F22384 F22441 F22450 F22455 F22464 F22465','yank','先撤 Celery 3.9.0。提到的 3.9.1 只属计划，后续 3.10.0rc1 取消，rc2 获准。'),
    ('F22866 F22464 F22465 F22797 F22868','date','F22866 题名 2 月 21 日，正文复用 1 月 26 日。先前同日轮已结，2 月 21 日轮尚待决，公告后证对应 59 项。'),
    ('F22972','date_typo','正文 arch 09，题名 March 09。'),
    ('F23176 F23129 F23177','name_typo','openlinage 在当批对应唯一 openlineage，缺 e。'),
    ('F23330 F23331 F23303','scope','edge 不在当次开票 PyPI 名单，SVN 中出现不代表投票范围。'),
    ('F23349 F23358 F23362 F23381 F23387 F23388','unresolved','F23358 提及并行候选，F23362 由开票人明确本轮 git 退出。首轮其余 48 个未见正式结果，另轮通过不能追认。'),
    ('F23910 F23973 F23975 F23976 F23982','version','正文 2.2.2 与候选 FAB 2.2.0rc1 冲突，结果未指明版本，第一份公告链接为 RC，F23982 首次明确更正公告到 2.2.0。'),
    ('F24337 F24338 F24408 F24478 F24479 F24627 F24660 F24661','plan','拟将两包改投 RC2，Amazon 明示变更到新版本 9.10.0rc1。Edge3 后续以 1.1.2rc2 另投。'),
    ('F24551 F24563 F24564 F24567','scope','Standard 1.4.1 发布后 3.0.3 约束更新、参考镜像重建，3.0.3 软件未改。'),
    ('F24638 F24639 F24659 F24660 F24661','vote','反对 Amazon 后改成 -0.5，开票人明示保留。分别计票不表示排除。'),
    ('F24810 F24814 F24815 F24821 F24886 F24887 F24856','scope','Redis 与 Standard 退出。Standard 后续另投，Redis 在该窗内未见恢复，讨论安装方式不构成发布。')
]
need = {i for row in rows for i in row[:4] if i}
need.update(i for ids,_,_ in conflicts for i in ids.split())
inputs = ['results/airflow.jsonl','results/batch3/new/airflow.jsonl']
X = {x['id']:x for f in inputs for x in map(json.loads,read(f).splitlines())}
assert len(X)==2847 and need<=X.keys()
for col,start in [(0,'[VOTE] Airflow Providers prepared on '),(2,'[RESULT][VOTE] Airflow Providers - '),
                  (3,'[ANNOUNCE] Apache Airflow Providers prepared on ')]:
    assert [i for i,x in X.items() if x['subject'].startswith(start)] == [
        row[col] for row in rows if row[col] and row[col]!='F22450']
assert {i for i,x in X.items() if 'yank' in x['top'].lower() and re.search(r'\byank[a-z]*\b',x['top'],re.I)}=={'F22365','F22384'}
assert {i for i,x in X.items() if x['thread']!=i and x['thread'] in {r[0] for r in rows}
        and x['author']==X[x['thread']]['author'] and re.search(r'(?i)\bexcluded\b',x['top'])}=={r[1] for r in rows if r[1]}

# Re-read original raw mbox envelopes, decoding the plain-text part independent of D's label tables.
raw,seen={},set()
mboxes = sorted((D/'sources').glob('airflow_*.mbox'))
assert len(mboxes)==9
for path in mboxes:
    rel=str(path.relative_to(D))
    inputs.append(rel)
    data=read(rel)
    ms=list(re.finditer(rb'^From dev-return-(\d+).*?@airflow.apache.org\s+([^\n]+)$',data,re.M))
    for seq,m in enumerate(ms):
        i='F'+m[1].decode()
        assert i not in seen and X[i]['line']==seq+1 and X[i]['file']==path.name
        assert X[i]['ts']==datetime.strptime(m[2].decode().strip(),'%a %b %d %H:%M:%S %Y').isoformat()
        seen.add(i)
        if i not in need: continue
        end=ms[seq+1].start() if seq+1<len(ms) else len(data)
        mail=BytesParser(policy=policy.default).parsebytes(data[m.end()+1:end])
        part=mail.get_body(preferencelist=('plain',))
        assert part and not mail.defects,i
        txt=part.get_content().replace('\r\n','\n').replace('\r','\n').strip()
        assert sha(txt.encode())==X[i]['body_sha'],i
        raw[i]=txt
assert set(X)==seen and need==set(raw)
def linklist(i):
    if not i:return {}
    links={}
    for line in raw[i].splitlines():
        line=line.strip()
        if not line.startswith('https://pypi.org/project/'): continue
        uri=urlsplit(line)
        project,name,ver=uri.path.strip('/').split('/')
        assert project=='project' and name.startswith('apache-airflow-providers-'),(i,name)
        name=name.removeprefix('apache-airflow-providers-')
        assert name not in links and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(rc\d+)?',ver),(i,line)
        links[name]=ver
    assert links and len(links)==X[i]['top'].count('https://pypi.org/project/'),i
    return links
def normalized(i):
    return ' '.join(X[i]['top'].lower().split())
def check_exclusions(i, names):
    z=normalized(i)
    if not names:
        assert not re.search(r'\b(?:exclu\w*|reject\w*|omit\w*|removed?|except|cancel\w*)\b',z),i
        return
    assert 'excluded' in z
    for name in names:
        text='openlinage' if i=='F23176' and name=='openlineage' else name.replace('-','.')
        assert text in z,(i,name)
rounds=[]
for start,notice,decision,ann,omit in rows:
    candidates=linklist(start)
    assert set(omit)<=candidates.keys()
    assert all('rc' in v for v in candidates.values())
    parts=[x for x in [start,notice,decision,ann] if x]
    assert parts==sorted(parts,key=lambda k:X[k]['ts'])
    assert len(set(X[i]['author'] for i in parts))==1
    if notice:
        assert X[notice]['thread']==start
        check_exclusions(notice,omit)
    if not decision:
        assert start=='F23349' and not ann and omit==['git']
        status='unresolved'
    elif decision=='F22450':
        assert not ann and X[decision]['thread']==start and 'vote is cancelled' in normalized(decision)
        status='cancelled'
    else:
        date=X[start]['subject'].split('prepared on ')[-1]
        assert date in X[decision]['subject'] and date in X[ann]['subject']
        assert 'have been accepted' in normalized(decision)
        check_exclusions(decision,omit)
        status='partial' if omit else 'approved'
    # All approval and omission judgments above precede checking any later announcement.
    announced=linklist(ann)
    correction='F23982' if ann=='F23976' else None
    corrected=linklist(correction)
    if correction:
        assert X[correction]['thread']==ann and X[ann]['author']==X[correction]['author']
        assert announced=={'fab':'2.2.0rc1'} and corrected=={'fab':'2.2.0'}
        assert '2.2.2' in normalized(start) and 'right link' in normalized(correction)
    confirmed={**announced,**corrected}
    if ann:
        assert confirmed=={n:v.split('rc')[0] for n,v in candidates.items() if n not in omit},start
    rounds.append(dict(start=start,candidates=candidates,notice=notice,notice_excluded=omit if notice else [],
                       decision=decision,status=status,excluded=omit,announcement=ann,announced=announced,
                       correction=correction,corrected=corrected,confirmed=confirmed))
assert '3.9.0' in raw['F22365'] and 'yanking' in normalized('F22384') and rounds[0]['confirmed']['celery']=='3.9.0'
assert 'january 26' in normalized('F22866') and 'arch 09' in normalized('F22972')
assert 'rc2' in normalized('F24338') and 'not having 9.9.1rc2' in normalized('F24408')
assert 'keep the release' in normalized('F24659') and '"-0.5"' in normalized('F24660')
assert 'not changed' in normalized('F24567')
old_link=re.search('https://lists.apache.org/thread/[a-z0-9]+',raw['F22464'])[0]
old_reused=[r['decision'] for r in rounds if r['announcement'] and r['decision']!='F22464' and old_link in raw[r['decision']]]
assert len(old_reused)==10
conflicts.append((' '.join(['F22464']+old_reused),'reused_url','十份结果件引用另一个线程 URL 的同时重复了 1 月 26 日轮链接。'))
summary=dict(messages=len(X),rounds=len(rows),candidates=sum(len(x['candidates'])for x in rounds),
             names=len(set(k for x in rounds for k in x['candidates'])),
             status=dict(Counter(x['status']for x in rounds)),
             pre_exclusion_notices=sum(bool(x['notice'])for x in rounds),
             pre_exclusion_rows=sum(len(x['notice_excluded'])for x in rounds),
             result_exclusion_rows=sum(len(x['excluded'])for x in rounds if x['status']=='partial'),
             announced=sum(len(x['announced'])for x in rounds),
             corrections=sum(len(x['corrected'])for x in rounds),yanks=len(YANKS))
assert summary['status']==dict(approved=16,partial=9,cancelled=1,unresolved=1)
assert (summary['candidates'],summary['announced'],summary['result_exclusion_rows'])==(727,663,14)
gold={'summary':summary, 'rounds':rounds,'yanks':YANKS,'sources':{i:X[i]['ts'] for i in sorted(need)},
      'conflicts':[dict(ids=ids.split(),kind=kind,note=note)for ids,kind,note in conflicts],
      'locator':{i:{k:X[i][k] for k in ['file','line','subject','body_sha']}for i in sorted(need)},
      'input_sha256':{f:SUMS[f]for f in inputs}}
b=(json.dumps(gold,ensure_ascii=False,indent=2)+'\n').encode()
out=HERE/'gold.json'
if sys.argv[1:]==['--build']:
    with out.open('xb') as fp:fp.write(b)
else:
    assert not sys.argv[1:] and out.read_bytes()==b
print(summary,sha(b))
