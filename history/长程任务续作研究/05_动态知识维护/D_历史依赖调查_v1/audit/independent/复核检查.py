"""核验独立标注表的邮件定位与清单。仅处理本目录四张标注表及已固定的 JSONL 数据。"""
from pathlib import Path
import csv, json, re, datetime
from collections import Counter
from datetime import datetime as DT
out=Path(__file__).resolve().parent
data=out.parents[1]/'results'
def write(name,rows):
    assert rows
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def scope(x):
    return set(re.findall(r'https://pypi.org/project/apache-airflow-providers-([\w-]+)/([\d.]+(?:rc\d+)?)/',x))
allrows=[]
packages=[]
byid={}
for project in ['airflow','arrow','maven','spark']:
    with (out/(project+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    messages=[json.loads(s) for s in (data/(project+'.jsonl')).read_text().splitlines()]
    byid.update({r['id']:r for r in messages})
    qt=[r for r in messages if '2025-01'<=r['ts']<'2025-04']
    cands=[r for r in qt if re.search(r'\b(?:vote|voting|ballot)s?\b',r['subject'],re.I)]
    starts=[r['id'] for r in cands if r['subject'].upper().startswith('[VOTE]') and '[RESULT]' not in r['subject'].upper()]
    assert starts==[r['start'] for r in rows],(starts,rows)
    print(project,len(qt),len(cands),len(rows),Counter(r['status']for r in rows),Counter(r['dependency']for r in rows))
    for c in rows:
        s=byid[c['start']]
        e=byid.get(c['decision'])
        needed=byid.get(c['needed'])
        assert c['scope'] and c['note'] and not None in c
        assert bool(e) == (c['status'] != 'unresolved')
        assert bool(needed) == (c['dependency'] in {'earlier','previous'})
        if e:
            assert e['j']>s['j'] and e['project']==s['project']
            for aid in c['action'].split():
                x=byid[aid]
                assert x['project']==project and x['j']>e['j'] and DT.fromisoformat(x['ts'])-DT.fromisoformat(e['ts'])<=datetime.timedelta(days=30),(s['id'],aid)
        prior=[]
        if needed:
            prior=[z for z in messages if s['j']<=z['j']<e['j'] and (s['thread']==z['thread'] or s['root_subj']==z['root_subj'])]
            rank=[z['id']for z in prior[::-1]].index(c['needed'])+1
            assert (rank>1) == (c['dependency']=='earlier')
            print('  ',c['decision'],'<--',c['needed'],rank,DT.fromisoformat(e['ts'])-DT.fromisoformat(needed['ts']))
        if project=='airflow' and 'Providers prepared' in s['subject']:
            initial=scope(s['body'])
            assert initial
            if e['id']=='F22596':
                assert 'apache-airflow-providers-fab 1.5.3rc1' in e['body']
            else:
                assert initial==scope((needed or e)['body']),s['id']
            excluded={'F22972':{'amazon'},'F23176':{'amazon','openlineage'}}.get(e['id'],set())
            announcement=c['action'] if c['status']!='cancel' else ''
            if announcement:
                released=scope(byid[announcement]['body'])
                approved={(pkg,version.split('rc')[0])for pkg,version in initial if pkg not in excluded}
                assert released==approved,(s['id'],released-approved,approved-released)
            for pkg,version in sorted(initial):
                status='cancel' if not announcement else 'excluded' if pkg in excluded else 'pass'
                packages.append(dict(start=s['id'],decision=e['id'],scope_from=(needed or e)['id'],provider=pkg,candidate=version,status=status,announcement=announcement,version_in_announcement=dict(released).get(pkg,'')if announcement else ''))
        allrows.append(dict(**c,start_utc=s['ts'],decision_utc=e['ts'] if e else '',needed_utc=needed['ts'] if needed else '',needed_rank=rank if needed else '',same_thread=(int(e['thread']==needed['thread']) if needed else '')))
print(len(allrows),Counter(r['dependency']for r in allrows),Counter(r['type']for r in allrows),Counter(r['status']for r in allrows))
print(len(packages),Counter(r['status']for r in packages))
write('逐轮判定.csv', allrows)
write('Airflow分包核对.csv', packages)

# 补全 809 封题名候选的归属。按人工核实的匹配起点联接同规范化题名，保留每封和异串。
subjects={}
for row in allrows:
    for id_ in [row['start'],row['decision']]:
        if id_:
            key=(byid[id_]['project'],byid[id_]['root_subj'])
            assert subjects.setdefault(key,row['start'])==row['start']
for id_,s in {'A33025':'A33008','S37630':'S37596','S37826':'S37748','S37954':'S37748'}.items():
    subjects[(byid[id_]['project'],byid[id_]['root_subj'])]=s
for start,result in {'F22298':'F22309','M143678':'M143705','M143679':'M143707','M143683':'M143706','M143689':'M143708'}.items():
    for id_ in [start,result]:
        subjects[(byid[id_]['project'],byid[id_]['root_subj'])]=start
for anchor in ['S37547','S37950']:
    subjects[(byid[anchor]['project'],byid[anchor]['root_subj'])]=''
corpus=[]
main={r['start']:r for r in allrows}
for r in byid.values():
    if not ('2025-01'<=r['ts']<'2025-04' and re.search(r'\b(?:vote|voting|ballot)s?\b',r['subject'],re.I)):continue
    s=subjects[(r['project'],r['root_subj'])]
    ident=r['id']
    if not s:role='旧串追问'
    elif s not in main:role='上季开票'
    elif s==ident:role='开票'
    elif main[s]['decision']==ident:role='首次决定或关票'
    elif ident in {'A33025','S37630','S37826','S37954','S37632'}:role='重报或更正'
    elif ident=='S37668':role='与 S37667 同消息重复'
    elif main[s]['decision'] and r['j']>byid[main[s]['decision']]['j']:role='决定后回复'
    else:role='其他回复'
    corpus.append(dict(id=ident,received_utc=r['ts'],start=s,role=role,thread=r['thread'],parent=r['parent'],problem=' '.join(r['problems'])))
assert len(corpus)==809
print('subject candidates',Counter(r['role']for r in corpus))
write('主题候选归属.csv',corpus)

