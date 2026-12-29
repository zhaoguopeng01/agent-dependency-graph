"""仅在本目录生成派生表。python3 -B audit/new_independent/复核.py [--check]"""
import csv,sys,json,io,re,hashlib
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime as DT
from functools import lru_cache
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent.parent))
from continue3 import series,T0,T1,T2,VOTE,RE,RESULT,flat
P=('airflow','arrow','maven','spark')
W={x['id']:x for p in P for x in series(p)}
Q=[k for k,x in W.items() if T0<=x['ts']<T1]
V=[k for k in Q if VOTE.search(W[k]['subject'])]
R=list(csv.DictReader((D/'判读.txt').open(),delimiter='|'))
assert all(None not in a and None not in a.values()for a in R)
starts={r['start']:r for r in R}
decisions={r['decision']:r for r in R if r['decision']!='-'}
assert len(R)==len(starts)==96 and len(decisions)==95
assert set(starts)&set(decisions)=={'S38660'}
assert all(k in V for k in starts)
check='--check' in sys.argv
def emit(n,data):
    file=D/n
    if check:assert data==file.read_bytes(),n
    else:file.write_bytes(data)
def table(name,rows):
    assert rows,name
    out=io.StringIO(newline='')
    w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    for row in rows:
        assert set(row)==set(rows[0])
        w.writerow(row)
    emit(name,out.getvalue().encode('utf-8-sig'))
def hours(a,b):return (DT.fromisoformat(W[b]['ts'])-DT.fromisoformat(W[a]['ts'])).total_seconds()/3600
def words(x):return re.sub(r'[\s>]+','',x['body']).casefold()
def title(k):return W[k]['root_subj']
def inrun(r,k):
    a=r['start'];d=r['decision']
    return W[k]['project']==W[a]['project'] and W[k]['j']>=W[a]['j'] and (d=='-'or W[k]['j']<W[d]['j']) and title(a)==title(k)
@lru_cache(None)
def providers(k):
    # 原件和层层引文保留相同的 PyPI 项目路径。允许公告更正中末尾无斜杠。
    return frozenset(re.findall(r'(?i)apache-airflow-providers-([a-z0-9-]+)/(\d+\.\d+\.\d+(?:rc\d+)?)(?=[/\s>]|$)',W[k]['body']))
specific={
'F23937':('51292','version release policy','(de)','(nl)','(zh-tw)','(pl)','(he)','(tr)','(ar)','translation owners'),
'F24040':('RoyLee1224','guan404ming','jason810496','Taiwanese Mandarin','51728'),
'F24387':('AIP-72','virtual assets','RBAC','AIP-56'),
'M144810':('maven-2297','maven-parent-45'),
'S38239':('basic geo','majority of geo','Sedona'),
'S38395':('apache/spark-connect-rust','sjrusso8/spark-connect-rs')}
def supports(a,k):
    if a in specific:
        compact=words(W[k])
        return all(q.lower().replace(' ','') in compact for q in specific[a])
    return providers(k)==providers(a) and bool(providers(a))
exclude={'F23576':{'amazon','snowflake'},'F23700':{'cncf-kubernetes'},'F24052':{'fab'},'F24295':{'edge3','amazon'}}
actions={'A33668','A33671','A33750','A33808','A33911','A33927'}
alt={'F23992':'只登记政策接纳及 PR，未把七组人员逐项纳入则当件足够。若要求七项逐人获批的明文，原串也没补充逐人确认。',
'F24083':'只报角色不注明语言时当件足够。按实际权限需区分语言。',
'F24512':'若只登记重载版通过和简化方向，结果已写明。落实目标与界面条件则补 F24511。',
'M144850':'只报版本与通过不区分轮次则当件足够。若需独立核实前轮撤销和换件，再查 M144802 和 M144789。',
'S38293':'若标准只要求新增地理空间类型，结果已足。多数函数保留插件为投票串中的分工澄清，并非另行通过的功能清单。',
'S38453':'若只报 Rust 客户端新库，结果已足。实际建库及代码起点要求两个仓库名。',
'F24013':'结果引述原开票件，命名与包归属仍属建议。后续验证性实现不能反推正式范围。',
'M144858':'公告岗需核对 3.8.x 预计末版。投票交接岗只需版本和本次处置。',
'S38660':'按候选拆轮，正文换标签和提交并重新开票，未声称 RC1 经明文否决。若只接受正式否决则 RC1 未有定论。',
'S38733':'结果已允许调整或停办。若另要求开发分支、发布人员安排等设计细节，需讨论串 S38692 等。',
'F24660':'F24659 先说保留 Amazon。整体通过仍须等 F24660。'}
components=[];rows=[];matches=[];acts=[];issues=[]
for r in R:
    a,d,q,w=r['start'],r['decision'],r['required'],r['witness']
    x=W[a];p=x['project'];e=W.get(d)
    core='unknown' if not e else 'current'
    remaining=[k for k in W if inrun(r,k)]
    assert remaining and remaining[0]==a
    usable=[];optional=[];rank=''
    if e:
        assert e['project']==p and hours(a,d)>0 and e['ts']<T2
        for k in (w+' '+r['followups']+' '+r['reissue']).split():
            assert W[k]['project']==p and 0<hours(d,k)<=720,(a,k)
            acts.append(dict(start=a,decision=d,event=k,utc=W[k]['ts'],hours_after=round(hours(d,k),4),role='reissue' if k in r['reissue'].split() else 'primary' if k==w else 'additional',subject=W[k]['subject']))
    else:assert r['status']=='unknown' and not q
    if q:
        rank=remaining[::-1].index(q)+1
        core='previous' if rank==1 else 'earlier'
        assert not supports(a,d)
        for u in series(p):
            if u['ts']>=e['ts']:break
            k=u['id'];ok=supports(a,k)
            if not ok and k not in remaining:continue
            category='insufficient'
            if ok:
                if k in remaining or (a=='F23576' and k in ('F23589','F23590','F23593','F23594')):
                    category='direct' if k==a else 'quoted'
                    usable.append(k)
                else:
                    category='context_only'
                    optional.append(k)
            matches.append(dict(start=a,decision=d,id=k,utc=u['ts'],thread=u['thread'],category=category,subject=u['subject'],source_count=len(providers(k)) if a not in specific else '',criteria=' / '.join(specific[a]) if a in specific else '整份组件及候选版本序对与原件相同'))
        assert usable[-1]==q,(a,q,usable,optional)
        assert all(hours(k,d)>0 for k in usable)
        if a not in specific:
            entries=providers(a);ann=providers(w);omit=exclude.get(a,set())
            assert len({v for v,n in entries})==len(entries)
            assert len(entries)==len(ann)+len(omit)
            assert {n for n,v in entries}-{n for n,v in ann}==omit
            for n,v in sorted(entries):
                stable=re.sub(r'rc\d+$','',v)
                rel=dict(ann).get(n,'')
                evidence=w
                if a=='F23910':
                    assert n=='fab' and rel=='2.2.0rc1'
                    assert 'apache-airflow-providers-fab/2.2.0\n' in W['F23982']['top']
                    evidence='F23982'
                else:assert rel==(''if n in omit else stable),(a,n,v,rel)
                components.append(dict(start=a,decision=d,required=q,provider=n,candidate=v,keep=int(n not in omit),announcement=w,version_as_announced=rel,confirmed_by=evidence,confirmed_version=stable if n not in omit else ''))
    if d in alt:issues.append(dict(start=a,decision=d,core=core,memo=alt[d]))
    rows.append(dict(project=p,start=a,start_utc=x['ts'],decision=d,decision_utc=e['ts']if e else '',kind=r['kind'],status=r['status'],core=core,scope=r['scope'],required=q,rank=rank,previous=remaining[-1],distance=e['j']-W[q]['j'] if q else '',hours_back=round(hours(q,d),4) if q else '',same_header_thread=int(e['thread']==x['thread'])if e else '',single_ids=' '.join(usable),context_ids=' '.join(optional),witness=w,followups=r['followups'],reissue=r['reissue'],released_in_decision=int(d in actions),note=r['reason']))
table('rounds.csv',rows)
table('evidence.csv',matches)
table('components.csv',components)
table('followups.csv',acts)
table('sensitivity.csv',issues)
print('rounds',len(rows),'status',Counter(r['status']for r in rows),'core',Counter(r['core']for r in rows))
print('refs',len(matches),Counter(m['category']for m in matches))
print('components',len(components),sum(x['keep']for x in components))
for z in rows:
    if z['required']:print(z['decision'],z['core'],z['required'],z['hours_back'],len(z['single_ids'].split()),z['context_ids'])
# 标题清单包括窗口内每一封。8 月只加与该批开票有关的同标题到件。
lookup=defaultdict(set)
for r in R:
    for c in ['start','decision','reissue']:
        if r[c] in W:lookup[title(r[c])].add(r['start'])
prior={
    title('A33572'):'A33551',title('A33716'):'A33294',title('S38281'):'S38180',
    title('M144485'):'M144459',title('M144517'):'M144459',title('M144652'):'M144459'}
assert all(W[k]['ts']<T0 for k in prior.values())
known={r['reissue']:r['start']for r in R if r['reissue']}
memo={
    'F23629':'先明确两包排除，尚无全批结果。','F23665':'关票无获选名单，等 F23666。','F23685':'结果后迟到票。',
    'F23731':'仅宣布本轮排除 cncf.kubernetes。','F23951':'与 F23952 同别名，非约束表态。','F23952':'另一封同人相同立场，不叠加独立人数。',
    'F24070':'FAB 例外改票。','F24074':'先确认排除 FAB，后报整批。','F24079':'迟到票。','F24111':'老 DISCUSS 串内的新表决。',
    'F24337':'在整批结果前先报排除。','F24410':'更新此前通过的方案，不撤销全部旧提案。',
    'F24470':'自称约束票。','F24471':'提醒需 PMC 资格。','F24472':'同人更正为非约束票。','F24511':'只报关票及将另发结果。','F24659':'仅先明确保留 Amazon。',
    'A33777':'补题名，A33776 已报通过。','A33888':'旧 C# 事项的条件计划，不重复开票。',
    'M144755':'结果后又到赞成。','M144757':'补列一人，未改变已通过结论。','M144853':'结果后到件。','M144870':'同题答复，不是另一次开票。',
    'S38287':'先报通过后收到的另一票。','S38391':'早于原件 20 秒的作者赞成与引文，不是单独开票。',
    'S38396':'明确搬入讨论串既有票。','S38467':'与 S38468 消息 ID 及内容一致。','S38468':'S38467 重刊。','S38652':'原 RC1 补传，标签未换。','S38660':'既为上一轮换件处置，又重新启动下一轮。','S38747':'报告取件失败，先反对。','S38751':'澄清邮件路径错误。','S38752':'更正后同人转赞成。'}
def match_title(k):
    x=W[k];t=title(k);a='';role=''
    if t in prior:
        a=prior[t];role='pre_period'
    elif t==title('S38654'):
        a='S38654';role='test_excluded'
    elif k in starts and k in decisions:
        a=decisions[k]['start']+' '+k;role='replacement_and_start'
    elif k in starts:
        a=k;role='start'
    elif k in decisions:
        a=decisions[k]['start'];role='decision'
    elif k in known:
        a=known[k];role='reissue'
    else:
        family=lookup[t];assert family,k
        if len(family)==1:a=next(iter(family))
        elif family=={'M144789','M144810'}:
            a=x['thread'];assert a in family
        elif family=={'S38645','S38660'}:
            a='S38660' if x['ts']>=W['S38660']['ts'] else 'S38645'
        else:raise ValueError((k,family))
        r=starts[a]
        if k=='S38391':role='out_of_order_quote'
        elif k in ('F23665','F24511'):role='closing'
        elif k in ('F23629','F23731','F24074','F24337','F24659'):role='partial_update'
        elif k in ('F24472','S38752'):role='changed_vote'
        elif k=='S38468':role='duplicate'
        elif r['decision']!='-' and x['ts']>W[r['decision']]['ts']:role='after'
        else:role='response'
    return dict(project=x['project'],id=k,utc=x['ts'],window='main' if x['ts']<T1 else 'followup',subject=x['subject'],thread=x['thread'],start=a,role=role,note=memo.get(k,''))
chosen=V+[k for k,x in W.items()if T1<=x['ts']<T2 and title(k) in lookup and VOTE.search(x['subject'])]
cand=[match_title(k)for k in chosen]
assert set(k for c in cand if c['role']in ('start','replacement_and_start')for k in c['start'].split())==set(starts)
assert {z['id']for z in cand if z['role'] in ('decision','replacement_and_start')}|{'A33874','F24013'}==set(decisions)
assert sum(r['window']=='main' for r in cand)==len(V)
table('subjects.csv',cand)
off={
 'F23589':('changed_subject','F23576','仅为测试排查改题，正文仍引完整候选。'),
 'F23688':('proposal','F24111','提议今后开票。'),
 'F23745':('lazy','F23813','2.x 维护期。'),'F23833':('lazy','F24004','Deadline 字段更名，后续称票多，但不是本批标题启动。'),
 'F23871':('lazy','F23917','Keycloak provider。'),'F23897':('proposal','F23937','拟请社区表决。'),
 'F24009':('lazy','F24036','增补德语负责人。'),'F24013':('decision','F23919','AIP-90 仅题名 RESULT，有开票原文。'),
 'F24039':('lazy','','阿拉伯语负责人，见赞成，未核到单列结论。'),'F24060':('lazy','F24089','法语。'),
 'F24115':('lazy','F24260','示例 DAG，从投票切换为默许。'),'F24137':('lazy','F24211','移除 Python 3.9 支持。'),
 'F24278':('proposal','F24387','预告 AIP-67 将重开。'),'F24460':('proposal','','询问是否应启动投票。'),
 'A33599':('proposal','A33606','建议请人启动。'),'A33627':('future_private','','招募志愿者，预告 PMC 另选人。'),
 'A33699':('proposal','A33700','说明准备启动。'),'A33874':('decision','A33848','ADBC 19，只有 RESULT 题名。'),
 'M144695':('discussion','','讨论何时切版本与投票。'),'S38352':('body_start','S38395','同一 Rust 事项在讨论题名中先收票，S38394 说明转串，S38396 明说搬票，不再加一轮。'),
 'S38393':('discussion','S38395','请另启正式题名。'),'S38394':('proposal','S38395','明确将承接旧票。'),
 'S38521':('proposal','S38545','准备后续另起表决。'),'S38643':('test_notice','S38654','在自动化讨论串中事前预告并请忽略。'),
 'S38663':('other_project','','Sedona 已发布消息，引用其投票。'),'S38702':('proposal','S38709','说明明日拟表决。')}
pat=re.compile(r'\b(?:vot(?:e|ing|ed|es)|ballots?)\b|\[\s*\]\s*\+1|lazy[ ,]+(?:consensus|concensus)',re.I)
broad=[]
for k in Q:
    x=W[k]
    if k in V:continue
    if k in off:category,target,note=off[k]
    elif pat.search(x['top']):category,target,note='mention','','未认定同一件内另有独立新投票。'
    elif pat.search(x['body']):category,target,note='body_or_quote','','仅全文命中，保留供按需回看。'
    else:continue
    broad.append(dict(project=x['project'],id=k,utc=x['ts'],subject=x['subject'],thread=x['thread'],role=category,see=target,note=note))
assert set(off)<={r['id']for r in broad}
table('outside.csv',broad)
def histogram(rr,field):return dict(Counter(r[field]for r in rr))
def stats(p):
    new=[x for x in series(p) if T0<=x['ts']<T2];q=[x for x in new if x['ts']<T1];rr=[r for r in rows if r['project']==p]
    ids={x['n'] for x in new}; m=defaultdict(list)
    for x in new:m[x['mid']].append(x['id'])
    repeat=[v for v in m.values()if len(v)>1]
    assert all(len({W[k]['body_sha']for k in v})==1 for v in repeat)
    return dict(messages=len(q),vote_subject=sum(x['id']in V for x in q),buffer=len(new)-len(q),rounds=len(rr),kinds=histogram(rr,'kind'),status=histogram(rr,'status'),core=histogram(rr,'core'),
        with_followup=sum(bool(r['witness'])for r in rr),gaps_in_May_Aug=sorted(set(range(min(ids),max(ids)+1))-ids),duplicates=repeat,
        empty=[x['id']for x in new if not x['body']],encoding_warnings=[x['id'] for x in new if x['problems']],
        missing_mid=[x['id']for x in new if x['mid'].startswith('missing')],unresolved_ref=[x['id']for x in new if x['refs'] and not x['parent']],
        source_sha256=hashlib.sha256((D.parent.parent/'results'/'batch3'/'new'/(p+'.jsonl')).read_bytes()).hexdigest())
agg=dict(rounds=len(R),messages=len(Q),subjects=len(V),subject_roles=histogram(cand[:len(V)],'role'),outside_roles=histogram(broad,'role'),kind=histogram(rows,'kind'),status=histogram(rows,'status'),core=histogram(rows,'core'),
    followup_rounds=sum(bool(r['witness'])for r in rows),distinct_primary=len({r['witness']for r in rows if r['witness']}),distinct_other_than_reissue=len({r['event']for r in acts if r['role']!='reissue'}),candidate_packages=len(components),
    retained_packages=sum(r['keep']for r in components),same_header_gap=sum(r['same_header_thread'] for r in rows if r['required']),exceed72h=[r['decision']for r in rows if r['required'] and r['hours_back']>72],
    projects={p:stats(p)for p in P})
emit('summary.json',(json.dumps(agg,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
print('summary',len(Q),len(V),agg['subject_roles'],agg['outside_roles'],agg['followup_rounds'],agg['distinct_primary'],agg['distinct_other_than_reissue'],agg['same_header_gap'])
print('check' if check else 'built','OK')
