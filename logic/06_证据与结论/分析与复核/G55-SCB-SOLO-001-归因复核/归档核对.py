"""D014. Inspect the sealed ledgers only. No host, scorer, inference or replay.
Without --export, compare all derived files to the saved copies byte for byte.
"""
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

out = Path(__file__).resolve().parent
root = out.parents[2]
run = root/'05_实验记录/G55-SCB-SOLO-001'
base = run/'原始记录'
corpus = root/'03_题库与标注/原始材料/StateChangeBench-v5/statechangebench_cases_001_050_v5.jsonl'
manifest = run/'SHA256SUMS'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
rows = lambda f: [json.loads(x) for x in f.read_text().splitlines()]
assert sys.flags.optimize == 0
assert sha(manifest) == '8c5cca60a15c7601090ea543923b0c32bdc1eb518039bd3f288e92f17b45cf6a'
assert sha(corpus) == '77d9c6c90e01a5bc5c1838d64cf523bd828c9a88c6f13711586409b976f60725'
for line in manifest.read_text().splitlines():
    digest, name = line.split('  ', 1)
    assert sha(run/name) == digest, name
copied = list(csv.DictReader((root/'01_关系网复用/迁移清单.csv').open(encoding='utf-8-sig')))
assert len(copied)==163 and all(sha(root/f['目标相对路径'])==f['副本SHA256'] for f in copied)
for summary,folder,names in [
    ('G55-SCB-ENV-001/原始记录/summary.json','StateChangeBench',['g_adapter.py','common.py','fixture.py']),
    ('G55-SCB-ENTRY-001/原始记录/acceptance/summary.json','StateChangeBench正式评测',
     ['formal_host.py','registry.json','wire.py'])]:
    files = json.loads((run.parent/summary).read_text())['files_sha256']
    assert all(sha(root/'04_方法与代码/关系网适配'/folder/f)==files[f] for f in names)
v = json.loads((base/'sealed_readout.json').read_text())
meta = {z['case_id']:z for z in v['logs']}
views = {k:{z['case_id']:z for z in lst} for k,lst in v['views'].items()}
draft = lambda t: f'work/claims-{t:04d}.md'
source = lambda t: f'inputs/{t:04d}.md'
join = lambda xs: ' | '.join(map(str,xs))
sources = lambda u: [x['path'] for x in u['origins']]
result = lambda rec: rec.get('answer',{}).get('result')
loc = lambda rec: rec.get('out','')
start = lambda rec: rec.get('packet',{}).get('start',{})
yn = lambda x: '' if x is None else ('是' if x else '否')
stat = Counter()
cases, histories, edges, hints, states, conflicts = [],[],[],[],[],[]

def scan(case):
    cid = case['case_id']
    h = len(case['history'])
    full = case['history'] + [case['new_observation']]
    book = {source(t):o for t,o in enumerate(full,1)}
    requests, latest, native, failure = {},{},{},{}
    for phase,directory in [('G','G55-only'),('N','native-continuation')]:
        for n,e in enumerate(rows(base/directory/(cid+'.jsonl')),1):
            ref = phase+str(n)
            kind = e['event']
            stat[kind] += 1
            if kind == 'request':
                assert e['body']['model']=='gpt-5.2-2025-12-11' and e['body']['reasoning']=={'effort':'none'}
                q = json.loads(e['body']['input'][1]['content'])
                t,role = q['step'],q['role']
                assert q['case_id']==cid and e['request'] not in requests
                assert q['observation_ids']=={source(j):full[j-1]['id'] for j in range(1,t+1)}
                assert q['start']['changes']==[{'at':t,'kind':'added','new':q['start']['changes'][0]['new']}]
                assert q['start']['sources'][q['start']['changes'][0]['new']][0]==source(t)
                assert not result(latest.get((t,role),{}))
                rec = dict(packet=q,ref=ref,answer={},out='',read=set())
                requests[e['request']] = latest[t,role] = rec
            elif kind=='output':
                r = requests[e['request']]
                assert not r['out'] and r['ref'][0]==phase
                r.update(answer=json.loads(e['content']),out=ref)
            elif kind=='failure':
                failure[phase]=(ref,e)
            elif kind=='native':
                if native:
                    for a,b in zip(native['stages'],e['output']['stages'],strict=True):
                        assert a['trace']==b['trace'] and a['inspection']==b['inspection']
                else:
                    native = e['output']
                    native_ref = ref
    assert len(requests)==meta[cid]['requests']
    for (t,role),rec in latest.items():
        packet = rec['packet']
        # Only the last request per callback contains the cumulative delivered reads.
        for turn in packet['turns']:
            op = turn['op'][0]
            assert op in ('full','changes')
            if role=='author':
                assert op=='full'
            for k,_,lo,hi,parts in ([turn['result']] if op=='full' else turn['result']):
                path = start(rec)['sources'][k][0]
                if parts:
                    assert parts == [[1,1,book[path]['text']]]
                    rec['read'].add(path)
        if role=='author':
            assert start(rec)['drafts']=={draft(j):result(latest[j,'author'])['text'] for j in range(1,t)}
            assert start(rec)['unlinked_changes']==[start(rec)['changes'][0]['new']]
            if t<=h and loc(rec).startswith('G'):
                stat['initial_history_result']+=1
        if role=='action':
            items = start(rec)['items']
            assert {x['path'] for x in items}=={draft(j) for j in range(1,t)}
            for x in items:
                j = next(j for j in range(1,t) if draft(j)==x['path'])
                old = result(latest[j,'author'])
                assert x['text']==old['text'] and x['lines']==[1,1] and len(old['uses'])==1
                assert [(o['path'],o['first'],o['last']) for o in x['declared']]==[
                    (o['path'],o['first'],o['last']) for o in old['uses'][0]['origins']]
                assert all(o['read'] and o['declared'] and o['same_text_now'] for o in x['declared'])
                assert 'links' not in x and 'later_support' not in x
                stat['items_verified']+=1
    return latest,native,(native_ref if native else ''),failure

for c in rows(corpus):
    cid=c['case_id']
    h=len(c['history'])
    t=h+1
    idx,native,nref,fail=scan(c)
    log=meta[cid]
    pred=views['explicit_text'].get(cid)
    label=next((k for k in ('strict','native','explicit_text') if cid in views[k]),'未纳入')
    step={o['id']:j for j,o in enumerate(c['history'],1)}
    pos={s['state_id']:step[s['evidence_id']] for s in c['old_states']}
    sid_by_path={draft(j):s for s,j in pos.items()}
    status={}
    if pred:
        for anchor,obs in pred['observations'].items():
            path=draft(step[obs])
            assert anchor==path+'#1'
            status[sid_by_path[path]]=(pred['statuses'][anchor],anchor in pred['invalidated'])
        assert set(status)==set(pos)
    targets=set(c['gold_propagated_invalidated_states'])
    direct=set(c['gold_direct_invalidated_states'])
    keep=set(c['gold_keep_states'])
    prop={z['state_id']:z for z in c['gold_propagation']}
    expected={(d['prerequisite'],d['dependent']) for d in c['dependency_edges']}
    pairs=set()
    if native:
        assert native['prediction']==pred
        assert native['profile']=='generic'
        for j,s in enumerate(native['stages'],1):
            route=s['trace']['route']
            assert not route['hits'] and route['incoming']==route['orphans'] and len(route['orphans'])==1
            assert all(r==['no-scope-contract'] for r in route['focus'].values())
            stat['native_stages']+=1
            stat['native_focus']+=len(route['focus'])
            if j>h:
                continue
            ins=s['inspection']
            assert not ins['support'] and not ins['refs']
            assert sources(ins['uses'][0])==sources(result(idx[j,'author'])['uses'][0])
            stat['native_history']+=1
            stat['native_origins']+=len(ins['uses'][0]['origins'])
            for link in ins['links']:
                assert link['certainty']=='review-only'
                u,w=sid_by_path[link['path']],sid_by_path[draft(j)]
                assert (u,w) not in pairs
                pairs.add((u,w))
                hints.append(dict(题号=cid,原始行=nref,旧稿对应状态=u,新稿对应状态=w,匹配线索=join(link['why']),
                                  类别=link['certainty'],参考同向依赖=yn((u,w) in expected),
                                  应失效下游=yn(w in targets),终稿下游失效=yn(status[w][1])))
    for j,obs in enumerate(c['history'],1):
        author=idx.get((j,'author'),{})
        r=result(author)
        nxt=idx.get((j+1,'action'),{})
        if r:
            assert source(j) in author['read']
            stat['history_results']+=1
            stat['uses']+=len(r['uses'])
            stat['draft_citations']+=sum(any(p.startswith('work/') for p in sources(u)) for u in r['uses'])
            stat['exact']+=r['text']==obs['text']
            stat['only_current_open']+=author['read']=={source(j)}
            stat['confirmed']+=bool(nxt)
        histories.append(dict(题号=cid,观察=obs['id'],状态=sid_by_path.get(draft(j),''),作者请求=author.get('ref',''),
            作者回复=loc(author),前稿可见数=len(start(author)['drafts']) if r else '',调取原件=join(sorted(author.get('read',[]))),
            正文逐字一致=yn(r['text']==obs['text'] if r else None),声明数=len(r['uses']) if r else '',
            每行声明=' / '.join(join(sources(u)) for u in r['uses']) if r else '',下一步可核声明=nxt.get('ref',''),
            观察正文=obs['text'],作者文本=r['text'].replace('\n',' ↵ ') if r else ''))
    for d in c['dependency_edges']:
        u,w=d['prerequisite'],d['dependent']
        i,j=pos[u],pos[w]
        a=idx.get((j,'author'),{})
        ok=(j+1,'action') in idx
        used=sources(result(a)['uses'][0]) if ok else []
        edges.append(dict(题号=cid,编号=d['edge_id'],前提=u,下游=w,类型=d['relation'],强度=d['strength'],
            备选组=d.get('support_group',''),前提步=i,下游步=j,下游应失效=yn(w in targets),先后='前提先到' if i<j else '前提后到',
            下游历史有后续记录=yn(ok),前提草稿可见=yn(draft(i) in start(a)['drafts'] if ok else None),
            调取前提原件=yn(source(i) in a['read'] if ok else None),登记前提原件=yn(source(i) in used if ok else None),
            登记前提草稿=yn(draft(i) in used if ok else None),历史回复=loc(a),完整图行=nref,
            同向候选=yn((u,w) in pairs if native else None),纳入口径=label,下游终判=status.get(w,('',))[0]))
    a,b,w=(idx.get((t,role),{}) for role in ('action','basis','author'))
    if a:
        assert result(a) and a['read']==set(map(source,range(1,t+1)))
    if w:
        assert result(w) and source(t) in w['read']
        if pred:
            assert w['read']==a['read']
    actions={z['id']:z for z in result(a) or []}
    item_ids={z['path']:z['id'] for z in start(a).get('items',[])}
    final_uses={sources(u)[0]:sources(u)[1:] for u in result(w)['uses']} if pred else {}
    notes={z[0]:z for z in start(w).get('review',[])+start(w).get('factual',[])}
    rejected=[]
    for (j,role),rec in idx.items():
        if role=='basis' and result(rec):
            key='basis_history' if j<t else 'basis_update'
            stat[key]+=1
            stat[key+'_read']+=int(source(j) in rec['read'])
        if role!='author' or j==1:
            continue
        act=idx[j,'action']
        old={z['id']:z for z in result(act)}
        for note in start(rec)['review']+start(rec)['factual']:
            k=note[0]
            if (note[4],note[6])==(old[k]['status'],old[k]['reason']):
                continue
            assert note[4:6]==['uncertain','uncertain']
            rb=idx.get((j,'basis'),{})
            s=sid_by_path.get(note[1],'')
            conflicts.append(dict(题号=cid,步=j,环节='更新' if j==t else '历史',状态=s,动作=old[k]['status'],
                依据=(result(rb) or {}).get(k,{}).get('mode',''),原生处理=note[4],原因=note[6],应失效下游=yn(s in targets),
                动作回复=loc(act),依据回复=loc(rb),作者请求=rec['ref']))
            rejected.append((k,old[k]['status'],note[6]))
    assert sorted(rejected)==sorted((r['item'],r['status_submitted'],r['native_reason']) for r in log['rejected'])
    read_delta=source(t) in b.get('read',set()) if result(b) else None
    if read_delta is False:
        assert c['new_observation']['text'] not in json.dumps(b['packet'],ensure_ascii=False)
        assert all(x['mode']=='stable' for x in result(b).values())
        stat['stable_without_delta']+=len(result(b))
    for s,j in pos.items():
        key=item_ids.get(draft(j))
        action=actions.get(key,{})
        paths={start(a)['sources'][q][0] for q in action.get('cite',[])}
        mode=(result(b) or {}).get(key,{}).get('mode','')
        note=notes.get(key)
        menu='明示' if note else ('仅编号' if key in start(w).get('other',[]) else '')
        if menu=='仅编号':
            assert action['status']=='keep' and mode=='stable'
        role='下游' if s in targets else '直接' if s in direct else '保留' if s in keep else '其他'
        p=prop.get(s,{})
        via=p.get('via_prerequisite')
        if s in targets:
            assert via and (via,s) in expected
        other=final_uses.get(draft(j),[])
        outcome,lost=status.get(s,('',None))
        if pred:
            assert draft(j) in final_uses
        root_lost=status.get(c['gold_topology']['root_state_id'],('',None))[1]
        states.append(dict(题号=cid,状态=s,参考组=role,层数=p.get('depth',''),传播前提=via or '',关系=p.get('relation',''),
            纳入口径=label,参考细状态=c['gold_status_after'][s],终稿状态=outcome,终稿失效=yn(lost),根判失效=yn(root_lost),
            动作=action.get('status',''),动作引证=join(sorted(paths)),动作引前提=yn(source(pos[via]) in paths if a and via else None),
            动作引更新=yn(source(t) in paths if a else None),依据=mode,依据调更新=yn(read_delta if mode else None),
            作者收到=menu,明示意见=note[4] if note else '',明示原因=note[6] if note else '',
            终稿其他依据=join(other),终稿引前提=yn(bool({source(pos[via]),draft(pos[via])}&set(other)) if via and pred else None),
            终稿引更新=yn(source(t) in other if pred else None),动作理由=action.get('reason',''),
            历史回复=loc(idx.get((j,'author'),{})),动作回复=loc(a),依据请求=b.get('ref','') if mode else '',
            依据回复=loc(b) if mode else '',作者请求=w.get('ref',''),作者回复=loc(w),完整图行=nref))
    first=fail.get('G',('',{}))
    first_end=first[1].get('where',{}).get('stage',t)
    first_note=''
    if log['first']=='response':
        rr=next(r for r in reversed(list(idx.values())) if r['ref'][0]=='G')
        if not rr['answer']:
            first_note='无可核文本'
        else:
            rejected_stable=[z for z in result(rr).values() if z['mode']=='stable']
            first_note='稳定附空理由' if any(z.get('reason')=='' for z in rejected_stable) else '稳定只附引用'
    if log.get('diagnostic_failure')=='bad source range':
        final=list(idx.values())[-1]
        assert all(op[0]=='segments' and all(seg[1:]==[1,200] for seg in op[1]) for op in final['answer']['read'])
    cases.append(dict(题号=cid,初次=log['first'],初次回复异常=first_note,初次中止位置=('历史' if first_end<t else '更新') if first[0] else '',
        初次失败行=first[0],续后=log['native'],续后失败行=fail.get('N',('',{}))[0],纳入口径=label,
        仍不可计原因=log.get('diagnostic_failure',''),请求数=log['requests'],续段新增=log['new_requests'],
        历史应写=h,历史已返回=sum((j,'author') in idx for j in range(1,t)),
        后续可核=sum((j+1,'action') in idx for j in range(1,t)),参考边=len(expected),候选数=len(pairs) if native else '',
        与参考同向=len(pairs&expected) if native else '',完整图行=nref,原生降级条数=len(rejected),
        更新动作回复=loc(a),更新依据回复=loc(b),独立依据调更新=yn(read_delta),更新作者回复=loc(w),
        声明检查通过=yn(bool(log.get('at_report'))),目标数=len(targets),
        下游命中=sum(status[s][1] for s in targets) if pred else '',误伤=join(sorted(s for s in keep if status[s][1])) if pred else ''))
assert [len(t) for t in (cases,histories,edges,hints,states,conflicts)]==[50,206,87,32,205,18]
assert stat['request']==1102 and stat['output']==1100
assert sum(bool(r['历史回复']) for r in states if r['参考组']=='下游')==45
assert sum(bool(r['动作']) for r in states if r['参考组']=='下游')==40
assert sum(r['前提草稿可见']=='是' for r in edges)==69
assert sum(r['前提草稿可见']=='是' and r['下游应失效']=='是' for r in edges)==44
assert sum(r['参考同向依赖']=='是' for r in hints)==10
assert len([r for r in conflicts if r['环节']=='更新' and r['应失效下游']=='是'])==1
assert sum(r['终稿失效']=='是' and r['参考组']=='保留' for r in states)==2
assert sum(r['初次中止位置']=='历史' for r in cases)==29
assert sum(bool(r['更新动作回复']) for r in cases)==39
assert sum(bool(r['更新作者回复']) for r in cases)==38
assert sum(r['声明检查通过']=='是' for r in cases)==37
target=[s for s in states if s['参考组']=='下游']
scored=[s for s in target if s['终稿状态']]
miss=[s for s in scored if s['终稿失效']=='否']
assert len(target)==52 and len(scored)==25 and len(miss)==16
assert Counter(s['动作'] for s in miss)=={'change':3,'uncertain':5,'keep':8}
assert sum(s['根判失效']=='是' for s in miss)==14
assert not any(s['动作引前提']=='是' for s in target)
assert not any(s['登记前提草稿']=='是' for s in edges)
assert sum(s['登记前提原件']=='是' for s in edges)==1
def emit(name,content):
    dest=out/name
    if sys.argv[1:]==['--export'] and not dest.exists():
        dest.write_bytes(content)
    assert dest.read_bytes()==content,name
for name,table in [('逐题覆盖',cases),('历史写入',histories),('参考依赖核对',edges),('原生候选',hints),
                   ('旧状态追踪',states),('下游目标追踪',target),('复核分歧',conflicts)]:
    buff=io.StringIO()
    writer=csv.DictWriter(buff,fieldnames=list(table[0]))
    writer.writeheader()
    writer.writerows(table)
    emit(name+'.csv',buff.getvalue().encode('utf-8-sig'))
emit('核验摘要.json',(json.dumps(dict(events=stat,manifest=sha(manifest),reference=sha(corpus),
    archived_readout=sha(base/'sealed_readout.json'),scored_targets=len(scored),missed=len(miss)),
    indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode())
print('Verified sealed inputs, evidence tables and totals',stat)

