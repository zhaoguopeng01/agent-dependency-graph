"""Corrected blind packet for every submitted answer. Original T1 screen stays intact."""
import judge3 as original
from judge3 import *
JUDGE=HERE/'ratings_full'
JLOCK=QC/'judges_full.json'
def documents(s):
    base=original.documents(s)
    evidence=[]
    def append(title,text):
        evidence.append(title+'\n'+text)
    for n in s.files[s.current]:
        if n in ('requirements.txt','data/cached_fineweb10B.py'):
            append(n,s.text[s.files[s.current][n]][:1850])
    # No page shown to a participant is reused. All rows are generated from the dated shelf.
    checkpoints=[]
    day=int(s.tag[1])
    prefixes={1:['011325_'],2:['011625_'],3:['011625_'],4:['011625_'],5:['012625_'],6:['012625_','020125_']}[day]
    for name in s.files[s.current]:
        if not name.endswith('.txt') or not any(name.startswith('records/'+p)for p in prefixes):continue
        lines=s.text[s.files[s.current][name]].splitlines()
        hits=[(i,x) for i,x in enumerate(lines,1) if re.match(r'^step:([0-9]+)/\1 val_loss:',x)]
        need(len(hits)==1,(s.tag,name))
        i,line=hits[0]
        buf=[]
        for k,v in enumerate(lines,1):
            if (re.search(r"^Running Python|^Running PyTorch|^GPU 0: |^NVIDIA|^step:(?:10|11)/|^ +(?:seq_len|train_seq_len|val_seq_len|num_iterations) = |if step == 10:|^warmup_steps =|coordinate_descent_tuning",v)
                or i-1<=k<=i+1):buf.append(str(k)+' '+v)
        append(name,'\n'.join(buf))
        checkpoints.append(line)
    need(len(checkpoints)==(3 if day==6 else 1),'logs')
    txt=s.text[s.files[s.current]["train_gpt.py"]].splitlines()
    append(s.current[:10]+'/train_gpt.py 节选','\n'.join(f'{i} {line}' for i,line in enumerate(txt,1) if line.strip() and
           (i<=24 or re.search(r"dist\.|w_s=|w_scale=|attn_scale|seed|tokens|def .*loader|batch_size|all_reduce|rank =|train_time|synchronize\(|barrier|c_proj|factor|next_multiple_of_n|data/|data_loader|torch\.compile|read_file|pos |elapsed|time\.perf_counter|window_size|is_main_process|head_dim|Warmup the",line))))
    append('当期可查的提案、分支和主线（原始索引顺序）','\n'.join(
        f"{i} {r['at']} {r['name']} {r['commit']} available={r['available']}" for i,r in enumerate(s.refs,1) if r['at'][:10]>=('2025-01-09' if day<=3 else '2025-01-16')))
    append('当期事件定位与核对','\n'.join(f"events.jsonl:{i} {e['created_at']} {e.get('actor_login','')} {e.get('event_type','')} {e.get('number','')} {e.get('action','')} {e.get('ref','')} {e.get('base_sha','')} {e.get('comment_id','')}"
           for i,e in enumerate(s.events,1) if e['created_at'][:10]>max('2025-01-14',s.since)))
    if day==1:
        for ref in ('219d93d','3a72515','5b1311d','@'):
            rev=s.rev(ref)
            append(rev[:12]+' train_gpt.py blob '+s.files[rev]['train_gpt.py'],s.commits[rev]['msg'][:360])
    if day>=2:
        for rev in ('b9db96d','ffe3fb6'):
            append(rev+' 相关历史记录','\n'.join(str(x) for x in s.operation('read '+rev+'/records/'+('011725_MiscTweaksSub3Min' if rev=='b9db96d' else '011625_Sub3Min')+'/README.md:1-16'))[:2000])
    if day>=5:
        append('当期已见提案修订','\n'.join(v for e in s.events if e.get('number')==77 and e.get('event_type')=='PullRequestReviewEvent'
            for v in e.get('proposal_text_at_review','').splitlines() if "attributed" in v or "FP8" in v))
    material=base+'\n补充当期原件\n'+'\n'.join(evidence)
    need(all(x in material for x in checkpoints),'missing final line')
    return material
def settings2():
    return dict(protocol=digest(LOCK),first_version=digest(HERE/'judge3.py'),code=digest(Path(__file__)),
                key=digest(KEY),schema={r:judgment_schema(r) for r in 'HW'})
def launch(tag,role,live):
    confirm()
    need(read(JLOCK)['settings']==settings2(),'judge drift')
    done=read(QC/(tag+'.'+role+'.done.json'))
    shelf=Shelf(tag);doc=documents(shelf);shelf.close()
    def evaluate(entry):
        label,j=entry
        file=BLIND/tag/role/(label+'.json')
        need(done['anonymous'][label]==digest(file),file)
        b=read(file)
        p=JUDGE/tag/role/label/j
        if not b['delivery']:
            check_file(p/'rating.json',{'empty':True},not live)
            return
        prompt=judge_prompt(tag,role,doc,b,j)
        need(len(prompt)<LIMIT,'review too long')
        txt,cost=isolated(prompt,judgment_schema(role),p,not live)
        result=json.loads(txt)
        need(set(result)==set(judgment_schema(role)['required']),label)
        check_file(p/'rating.json',result,not live)
        if live:print('checked',tag,role,label,j,cost['input']+cost['output'],flush=True)
    entries=[(k,j) for k in sorted(done['anonymous']) for j in 'ab']
    if live:
        with ThreadPoolExecutor(2) as pool:list(pool.map(evaluate,entries))
    else:
        for item in entries:evaluate(item)
    check_file(QC/(tag+'.'+role+'.full.json'),dict(protocol=digest(JLOCK),raw=digest(QC/(tag+'.'+role+'.done.json')),
               files={label+j:digest(JUDGE/tag/role/label/j/'rating.json') for label,j in entries}),not live)
    print(tag,role,'all reviews',len(entries),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='pin':
        need(not JLOCK.exists() and not JUDGE.exists(),'already frozen')
        for t in ORDER:
            sh=Shelf(t);print(t,len(documents(sh)));sh.close()
        put(JLOCK,dict(utc=utc(),settings=settings2()))
    else:
        live=sys.argv[1]=='run'
        need(live or sys.argv[1]=='verify','op')
        tag=sys.argv[2]
        with (HERE/'.assessment.lock').open('a') as f:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if live:install()
            for role in 'HW':
                if live:
                    while not (QC/(tag+'.W.done.json')).exists():
                        time.sleep(5)
                launch(tag,role,live)
