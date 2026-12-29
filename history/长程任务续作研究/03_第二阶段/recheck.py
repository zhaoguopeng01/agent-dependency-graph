"""Independent checks against raw TC39 transcripts and saved model outputs.
Offline. Reconstruct prompts with the frozen workspace implementation. Re-score without grade.evaluate.
Detect tampering after the first audit using a second content manifest saved at close.
"""
import re, sys, json, csv, hashlib, collections, statistics as st
from pathlib import Path
from workspace import Office, source
import agent
D=Path(__file__).resolve().parent
load=lambda p: json.loads(Path(p).read_text())
sha=lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
LOCK='2bca58f152c6e7dc91f6e31f88ba47a850aa1acc13f6f913a99b5c2f151fb4e1'
ARMS=['v1','v2','short','full','repeat','evidence']
def independently_resolve(cat,tasks,labels):
 for k,meta in cat.items():
    p=D/'sources'/meta['path']
    raw=p.read_bytes()
    assert hashlib.sha1(b'blob %d\000'%len(raw)+raw).hexdigest()==meta['git']
    assert len(raw)==meta['bytes'] and len(p.read_text().splitlines())==meta['lines']
 records={}
 for row in (D/'tracks.tsv').read_text().splitlines():
    k,topic,*items,cut=row.split('\t')
    refs=[]
    for ref in items:
        date,pos,out=ref.split(':')
        ymd,start=date.split('_')
        candidates=[d for d in cat if d.startswith('N20'+ymd[:4]+'_') and re.search('[-_]0?'+str(int(ymd[-2:]))+'[a-z]*$',d)]
        assert len(candidates)==1,(k,date,candidates)
        doc=candidates[0]
        original=source(cat[doc]['path'])
        start=int(start);pos=int(pos)
        assert original[start-1].startswith('## ') and original[pos-1].strip()
        end=next((j for j in range(start,len(original)) if re.match(r'^##\s+\S',original[j])),len(original))
        while not original[end-1].strip():end-=1
        assert start<pos<=end
        action='WATCH' if out=='H' else ('RELEASE' if out=='4' else ('CHECK' if '?' in out else 'REVIEW'))
        rec=dict(doc=doc,month=cat[doc]['month'],outcome=out,action=action,opening=start,anchor=pos,closing=end,
             anchor_sha256=hashlib.sha256(original[pos-1].encode()).hexdigest())
        assert all(labels[k][len(refs)][ky]==v for ky,v in rec.items()),(k,rec)
        refs.append(rec)
    assert tasks[k]['title']==topic and tasks[k]['checkpoints']==[refs[0]['month'],refs[1]['month'],cut]
    hint=(D/'supplement'/f'{k}.txt').read_text().splitlines()[2:]
    expected=[start]+list(range(max(start+1,pos-3),min(end,pos+3)+1))
    assert hint==[doc+':'+str(i)+' '+original[i-1] for i in expected if original[i-1].strip()]
    records[k]=refs
 assert len(records)==len(tasks)==24
 return records

def replay(folder,t,refs,cat):
 arm=folder.name;phase={'v1':0,'v2':1}.get(arm,2);prior=[]
 for prev in ['v1','v2'][:phase]:
    prior.append({k:(folder.parent/prev/n).read_text() for k,n in [('brief','brief.md'),('queue','queue.json')]})
 desk=Office(t,phase,arm,prior)
 assert all(g['doc'] in desk.files for g in refs)
 assert max(v['month']for v in desk.files.values())<=t['checkpoints'][phase]
 more=(D/'supplement'/(t['code']+'.txt')).read_text() if arm=='evidence' else ''
 inst=desk.instructions()+more
 r=load(folder/'final.json')
 assert r['start']==desk.info() and r['attached']==bool(more)
 logs=[];seen=set();ops=collections.Counter();stale=0;bytes_obs=0;nc=0;prompts=0;completion=0;sec=0;cache=0
 turns=sorted(folder.glob('turn-*'))
 assert r['turns']==len(turns)>0
 anchor=refs[-1]['doc'],refs[-1]['anchor']
 found=0 if more else None;final_anchor=bool(more);folded=0;more_pages=0
 for j,p in enumerate(turns,1):
    assert p.name=='turn-%03d'%j
    req=load(p/'request.json');ans=load(p/'result.json')
    agent.validate(ans)
    text=agent.render(inst,logs)
    assert req['messages']==[dict(role='user',content=text)]
    assert req==agent.gpt_api.payload(text,model=agent.MODEL,effort=agent.EFFORT,schema=agent.SCHEMA)
    assert not ans['audit']['backend_internal_instructions_verified']
    u=ans['usage'];prompts+=u['prompt_tokens'];completion+=u['completion_tokens'];sec+=ans['audit']['elapsed_seconds']
    cache+=u.get('prompt_tokens_details',{}).get('cached_tokens',0)
    item=json.loads(ans['choices'][0]['message']['content'])
    if '已折叠，可按原结果页码' in text:folded+=1
    if j==len(turns):
        assert item==r['answer'] and item['ops']==[]
        final_anchor=(anchor[0]+':'+str(anchor[1])+' '+source(cat[anchor[0]]['path'])[anchor[1]-1]) in text
        break
    assert item['ops']
    ans_str=desk.request(item['ops'])
    assert (p/'observation.txt').read_text()==ans_str
    bytes_obs+=len(ans_str.encode())
    ops.update(op.split()[0].lower() for op in item['ops'] if op.strip())
    stale+=sum('v1-' in op for op in item['ops'])
    logs.append('操作 '+agent.compact(item['ops'])+'\n'+ans_str+'\n')
    for line in ans_str.splitlines():
        m=re.match(r'^([GN][^:\s]+):([0-9]+) (.*)$',line)
        if m:
            d,n,s=m.groups();n=int(n);assert d in desk.files
            original=source(cat[d]['path'])[n-1]
            assert original==s or (original.startswith('## ') and s.startswith(original+' [L'))
            if s.startswith('## '):nc+=1
            seen.add((d,n))
    if found is None and anchor in seen:found=j
 assert r['trace']==json.loads(json.dumps(desk.traces))
 assert seen=={tuple(m) for z in r['trace'] for m in z['seen']}
 assert [prompts,completion,round(sec,4)]==[r['new_input'],r['output'],r['seconds']]
 out='# 跟进简报\n'
 for rec in item['brief']:out+='\n'+rec['id']+' · '+rec['value']+' · '+rec['doc']+'\n'+rec['note']+'\n'
 assert (folder/'brief.md').read_text()==out
 todo=load(folder/'queue.json')
 assert todo==dict(queue=item['queue'],ticket=item['ticket'])
 ids=list('ABC')[:len(refs)];ix={a['id']:a for a in item['brief']};act={a['id']:a['action'] for a in todo['queue']}
 shape=sorted([x['id'] for x in item['brief']])==ids==sorted([x['id']for x in todo['queue']])
 values=[ix.get(i,{}).get('value')==x['outcome']for i,x in zip(ids,refs)]
 docs=[ix.get(i,{}).get('doc')==x['doc']for i,x in zip(ids,refs)]
 other=[act.get(i)==x['action'] and bool(ix.get(i,{}).get('note','').strip()) for i,x in zip(ids,refs)]
 core=(shape and todo['ticket']==t['account'] and all(values+other))
 g=refs[-1]
 section=bool(more) or any(d==g['doc'] and g['opening']<n<=g['closing']for d,n in seen)
 exposed={d for d,n in seen}
 bodies={d for d,n in seen if not source(cat[d]['path'])[n-1].lstrip().startswith('#')}
 wrong=[]
 for ii,i in enumerate(ids):
    wrong+=[i+f for f,v in [('决定',values[ii]),('引用',docs[ii]),('处置或说明',other[ii])] if not v]
 if not shape or todo['ticket']!=t['account']:wrong.append('格式或工单')
 return dict(id=t['code'],arm=arm,ok=int(core and all(docs)),core=int(core),latest=int(values[-1]),
    latest_doc=int(docs[-1]),miss=int(not values[-1] and not section),no_anchor=int(found is None),no_section=int(not section),
    seen_wrong=int(not values[-1] and found is not None),old_mistakes=sum(not all(x) for x in list(zip(values,docs,other))[:-1]),
    inp=prompts,out=completion,turns=len(turns),seconds=round(sec,4),touched=len(exposed),seen_lines=len(seen),
    body_docs=len(bodies),opened_v1=stale,cache=cache,observation_bytes=bytes_obs,anchor_step=found,folded=folded,
    anchor_final=int(final_anchor),errors='、'.join(wrong),n_commands=sum(ops.values()),
    **{op:ops[op] for op in ['list','grep','outline','decisions','read','more']})

def savecsv(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='')as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def run(close=False):
 assert __debug__ and sha(D/'tc.lock.json')==LOCK
 lk=agent.check();cat=load(D/'meta/catalog.json');tasks=load(D/'meta/tasks.json')
 gold=independently_resolve(cat,tasks,load(D/'judge/tc.json'))
 rows=[];dst=D/'analysis';dst.mkdir(exist_ok=True)
 for tid in sum(lk['batches'],[]):
    for a in ['v1','v2']+lk['order'][tid]:
        folder=D/'out'/tid/a
        if (folder/'final.json').exists():
            rows.append(replay(folder,tasks[tid],gold[tid][:dict(v1=1,v2=2).get(a,3)],cat))
 if not rows:
    print('sources only');return
 public={(i['id'],i['arm']):i for i in load(dst/'tc_items.json')} if (dst/'tc_items.json').exists() else {}
 common=0
 for row in rows:
    val=public.get((row['id'],row['arm']))
    if val:
        assert all(v==val[k] for k,v in row.items() if k in val)
        common+=1
 assert common==len(public)
 savecsv(dst/'replay.csv',rows)
 count=len(rows)
 totals={k:sum(r[k] for r in rows) for k in ['turns','inp','out','cache','n_commands','seconds','opened_v1','folded']}
 totals['seconds']=round(totals['seconds'],3)
 stats={}
 for arm in ARMS:
    part=[r for r in rows if r['arm']==arm]
    if not part:continue
    stats[arm]=dict(n=len(part),touched_gt5=sum(r['touched']>5 for r in part),body_gt5=sum(r['body_docs']>5 for r in part),
           max_touched=max(r['touched']for r in part),med_body=st.median(r['body_docs']for r in part),
           anchor_final=sum(r['anchor_final']for r in part),**{f:sum(bool(r[f]) for r in part) for f in ['list','grep','outline','decisions','read','more']})
 main=dict(lock=LOCK,complete_sessions=count,compared_sessions=common,reference_events=sum(map(len,gold.values())),sources=len(cat),totals=totals,arms=stats)
 (dst/'recheck.json').write_text(json.dumps(main,ensure_ascii=False,indent=2)+'\n')
 print('Verified',count,'sessions,',common,'cross-checked,',totals)
 if close:
    assert common==count
    record={str(p.relative_to(D)):sha(p) for p in sorted((D/'out').rglob('*')) if p.is_file()}
    at=dst/'predictions.sha256.json'
    if at.exists():assert load(at)==record
    else:at.write_text(json.dumps(record,indent=1)+'\n')
    print('Closed',len(record),sha(at))
if __name__=='__main__':run('--close' in sys.argv)

