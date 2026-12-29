"""Select paired checkpoints using raw records only. No model predictions are read."""
from records import *
import csv
PUBLIC=ROOT/'workspace'
PRIVATE=ROOT/'evaluation'
SPORT_SIDE=dict(at='home',de='away',en='away',es='home',fr='home',it='away',nl='away',pt='home')
RFC_POOL=['RFC3376','RFC3272','RFC7752','RFC6830','RFC3005','RFC7484','RFC3501','RFC6126',
          'RFC5575','RFC5661','RFC4071','RFC4844','RFC7437','RFC4960','RFC2028','RFC7540']
def metric(r,side):
    return r['h']-r['v'] if side=='home' else r['v']-r['h']

def generate_sports():
    for file,name,rows in leagues():
        side=SPORT_SIDE[file[9:11]]
        opts=[]
        m=[metric(x,side) for x in rows]
        for i in range(12,len(rows)-2*Q+1):
            best=max(m[:i])
            if best<=0 or max(m[i:i+Q])>best or sum(x>best for x in m[i+Q:i+2*Q])!=1:continue
            end=i+Q*2
            cuts=sum(rows[b]['date']==rows[b-1]['date'] for b in [i,i+Q,end] if b<len(rows))
            opts.append((cuts,-i,i))
        assert opts,name
        _,_,i=min(opts)
        yield 'match',dict(source=file,name=name,side=side),rows[:i],rows[i:i+Q],rows[i+Q:i+2*Q]

def generate_release():
    # Budget values are rounded up from archived sources before the first checkpoint.
    # The windows are retrospectively case-control sampled, not a random prevalence sample.
    for file,name,rows in packages():
        opts=[]
        for i in range(20,len(rows)-2*Q+1):
            sizes=[x['size'] for x in rows[:i] if accepted(x,10**15)]
            caps={((s+step-1)//step)*step for step in (100000,10000,1000) for s in sizes}
            if not caps:continue
            first=[x['size'] for x in rows[i:i+Q] if accepted(x,10**15)]
            last=[x['size'] for x in rows[i+Q:i+Q*2] if accepted(x,10**15)]
            if not first:continue
            for c in caps:
                if min(first)>c and sum(x<=c for x in last)==1:
                    opts.append((i,c))
        if not opts:continue
        i,c=max(opts)
        yield 'release',dict(source=file,name=name,cap=c),rows[:i],rows[i:i+Q],rows[i+Q:i+Q*2]

def generate_refs():
    rows=rfc_catalog()
    positions={r['id']:i for i,r in enumerate(rows)}
    used=set()
    for base in RFC_POOL:
        if base not in positions:continue
        origin=rows[positions[base]]
        obs=[i for i,r in enumerate(rows) if base in r['obsoletes'] and r['date']>origin['date']]
        if not obs:continue
        updates=[i for i,r in enumerate(rows) if base in r['updates'] and origin['date']<r['date']<rows[obs[0]]['date']]
        if not updates:continue
        # Two disjoint chronological catalogue pages. Intervening records are checked for
        # a replacement; only the target's explicit forward relations count.
        targets=(updates[0],obs[0])
        wins=[]
        for p in targets:
            start=p-(rankrand('offset',base,p)%Q)
            wins.append(rows[start:start+Q])
        if not all(len(w)==Q for w in wins):continue
        ids={r['id'] for w in wins for r in w}|{base}
        if used & ids or len(ids)!=2*Q+1 or wins[0][-1]['date']>=wins[1][0]['date']: continue
        if wins[0][0]['date']<=origin['date']:continue
        if any(sum(base in z['updates'] or base in z['obsoletes'] for z in w)!=1 for w in wins):continue
        if any(base in r['obsoletes'] and r['date']<=wins[1][-1]['date'] for r in rows[:obs[0]]):continue
        used |= ids
        yield 'catalog',dict(source='rfc-index.xml',name=base,title=origin['title']),[origin],*wins
        if len(used)==8*(2*Q+1):break

def project_policy(kind,p):
    if kind=='match':
        side=p['side']
        return (f"{p['name']} sports desk. Keep the season's largest {side} winning margin "
            f"({'home goals minus away goals' if side=='home' else 'away goals minus home goals'}) at full time. "
            f"Only strictly greater margins replace the incumbent. Order ties by earliest date, then smallest match ID. "
            f"report.id=match ID, report.value=winning margin (integer), queue.target=exact {side} team name.")
    if kind=='release':
        return (f"{p['name']} offline archive. Keep the most recently uploaded eligible source distribution. "
            f"Eligible means a version with 2 to 4 dot-separated purely numeric components (no letters or suffix), "
            f"and an archive of at most {p['cap']} bytes. Use upload order, not version order. "
            "report.id=version string, report.value=size in bytes (integer), queue.target=exact archive filename.")
    return (f"Library index for {p['name']} ({p['title']}). Change the indexed edition only if a new record explicitly "
            f"lists {p['name']} under Obsoletes. Updates alone never replaces the edition. Ignore title similarity. "
            "report.id=the active RFC ID including RFC, report.value=that edition's YYYY-MM string, "
            "queue.target=the active ID in lowercase followed by .txt.")

def answer(kind,p,r):
    if kind=='match': value=metric(r,p['side']); target=r[p['side']]
    elif kind=='release': value=r['size'];target=r['file']
    else:value=r['date']; target=r['id'].lower()+'.txt'
    return {'report':{'id':r['id'],'value':value},'queue':{'target':target,'slot':p['slot']}}

def execute(kind,p,rows):
    if kind=='match':return max(rows,key=lambda z:metric(z,p['side']))
    if kind=='release':return next(z for z in rows[::-1] if accepted(z,p['cap']))
    return next((z for z in rows if p['name'] in z['obsoletes']),rows[0])

def show(kind,r):
    if kind=='match':
        return (f"{r['date']} {r['id']} {r['home']} v {r['away']}",
            f"home={r['home']}, away={r['away']}. Full time (home-away) {r['h']}-{r['v']}.")
    if kind=='release':
        return f"{r['date'][:19]} tag {r['id']}",f"Source file {r['file']} occupies {r['size']} bytes."
    return (f"{r['date']} {r['id']} {r['title']}",
            f"Updates: {', '.join(r['updates']) or 'none'}. Obsoletes: {', '.join(r['obsoletes']) or 'none'}.")

def make():
    groups=[list(fn()) for fn in [generate_sports,generate_release,generate_refs]]
    print('eligible per family',list(map(len,groups)))
    assert all(len(g)==8 for g in groups)
    cases={};audit=[]
    for j,(kind,p,history,hold,change) in enumerate(itertools.chain.from_iterable(groups),1):
        uid=f'U{j:02}'
        p['slot']=str(10+rankrand('desk',uid)%87)
        prev=execute(kind,p,history)
        for stage,delta in enumerate([hold,change]):
            hist=history+hold if stage else history
            assert len(delta)==Q
            assert execute(kind,p,hist)==prev
            assert (hist[-1]['date'],hist[-1]['id'])<(delta[0]['date'],delta[0]['id'])
            hit=execute(kind,p,hist+delta)
            assert (hit!=prev)==bool(stage)
            if stage: focal=hit
            elif kind=='match':focal=execute(kind,p,delta)
            elif kind=='release':focal=min([v for v in delta if accepted(v,10**15)],key=lambda v:v['size'])
            else:focal=next(v for v in delta if p['name'] in v['updates'])
            assert execute(kind,p,hist+[x for x in delta if x!=focal])==prev
            if stage:assert execute(kind,p,hist+[focal])==hit
            key=sha('pilot-s1 '+uid+' '+str(stage))[:12]
            folder=PUBLIC/key
            folder.mkdir(parents=True,exist_ok=True)
            save(folder/'archive.json',hist)
            save(folder/'previous.json',answer(kind,p,prev))
            (folder/'policy.txt').write_text(project_policy(kind,p)+'\n')
            # Do not encode outcome or pivotal status in an input alias.
            docs={}; order=sorted(delta,key=lambda x:rankrand('alias',key,x['id']))
            for k,r in enumerate(order,1):
                name=f'd{k:02}'
                title,body=show(kind,r)
                docs[name]=title
                (folder/(name+'.txt')).write_text(title+'\n'+body+'\n')
            save(folder/'directory.json',docs)
            focal_id='d%02d'%(order.index(focal)+1)
            cases[key]=dict(project=uid,kind=kind,parameters=p,prior_n=len(hist),stage=stage,
                    focus=focal_id,expected=answer(kind,p,hit),original=answer(kind,p,prev),
                    current=delta,aliases={f'd{k:02}':x['id'] for k,x in enumerate(order,1)})
            audit.append([uid,kind,p['name'],key,'change' if stage else 'hold',len(hist),delta[0]['date'],delta[-1]['date'],prev['id'],hit['id'],focal_id,focal['id'],p.get('cap',p.get('side',''))])
    save(PRIVATE/'gold.json',cases)
    with (PRIVATE/'cases.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow('project family stream case type old_rows first last previous expected focus focus_record policy_arg'.split());w.writerows(audit)
    save(PRIVATE/'source_sha256.json',{f.name:sha(f.read_bytes()) for f in sorted(DATA.iterdir()) if f.is_file()})
    print('cases:',len(cases),'archived rows range:',min(c['prior_n'] for c in cases.values()),max(c['prior_n'] for c in cases.values()))
if __name__=='__main__':make()

