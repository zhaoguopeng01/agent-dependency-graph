"""Technical replay, cost, exposure, and adjudication support. Does not run a model."""
from panel3 import *
import collections,itertools
REPORT=HERE/'reports'
def per_session(tag,role,m):
    r=RUN/tag/role/m
    end=read(r/'final.json')
    start=read(r/'start.json')
    result=dict(tag=tag,role=role,method=m,anonymous=read(LOCK)['private'][tag][role][m],status=end['status'],
        text_chars=len(end['delivery']),note_chars=len(end['notes']),source_chars=start['source_len'],steps=end['steps'],**end['cost'])
    logs=[]
    if (r/'opening.json').exists():logs.append(read(r/'opening.json'))
    chars=[]
    uniq=set()
    visits=0;totalbytes=0;resent=0
    seenlines=set();seenfiles=set()
    commands=[];never=set();freshbytes=0;timestamps=[];exposures=[];cuids=[]
    for s in sorted(r.glob('step*')):
        req=read(s/'request.json')
        v=read(s/'visibility.json');bill=read(s/'usage.json')
        answer,=s.glob('try*/answer.json');resp=read(answer);z=resp['raw']
        a=z['audit']
        event=resp['public_usage'][-1]
        need(z['model']==bridge.GM and a['binary_sha256']==identity_cached and a['client']=='codex-cli 0.180.0-alpha.2' and a['authentication']=='chatgpt',s)
        need(a['base_instructions']==a['developer_instructions']=='' and a['isolated_dynamic_tools'] and a['per_call_ephemeral']
             and a['inherited_sources']==a['tools_requested']==0 and a['effort']=='medium' and not a['backend_internal_instructions_verified'],s)
        need(set(a['agent_items'])<={'reasoning','userMessage','agentMessage'} and a['agent_items'].count('userMessage')==1,s)
        need(len(req['messages'])==1 and req['messages'][0]['role']=='user' and bill['thread']==event['thread'] and event['window']==475000,s)
        need(bill['input']+bill['output']==event['total']['totalTokens'] and 0<=bill['cached']<=bill['input'],s)
        need(bill['chars']==v['chars']<=LIMIT and len(req['messages'][0]['content'])==v['chars'],s)
        cuids.append(bill['thread'])
        chars.append(v['chars'])
        timestamps.append([read(answer.parent/'start.json')['utc'],resp['utc']])
        folded=v['folded']
        nbytes=0
        current=[]
        for i,ob in enumerate(logs):
            if i<folded:continue
            current.extend(ob['shown'])
            nbytes+=len(ob['text'].encode())
            if i+1<len(logs):resent+=len(ob['text'].encode())
        totalbytes+=nbytes
        action=read(s/'action.json')
        exposures.append(dict(i=len(chars),folds=folded,chars=v['chars'],input=bill['input'],cached=bill['cached'],page_bytes=nbytes,
                              pages=current,ops=action['ops'],prior_used=bool(start['previous'])))
        if (s/'observation.json').exists():
            commands.extend(action['ops'])
            logs.append(read(s/'observation.json'))
    for ob in logs:
        never.update(ob['queued']);never.difference_update(ob['shown'])
        for k,n,off,size,h in ob['seen']:
            visits+=size;seenfiles.add(k)
            if (k,n,off,h) not in seenlines:
                freshbytes+=size
                seenlines.add((k,n,off,h))
            uniq.add(h)
    note=end['notes']
    result.update(max_chars=max(chars),max_input=max(o['input'] for o in exposures),
                  n_commands=len(commands),searches=[cmd.split()[0] if cmd.split() else '' for cmd in commands],
                  raw_chars=visits,unique_locator_chars=freshbytes,sources=len(seenfiles),pages_never_displayed=len(never),
                  n_folded=sum(o['folds']>0 for o in exposures),max_folded=max(o['folds'] for o in exposures),
                  redelivery_bytes=resent,archive_page_bytes=totalbytes,
                  missing_prior=(role=='H' and int(tag[1])>1 and '前期缺稿' in read(r/'step001/request.json')['messages'][0]['content']),
                  hardware_seconds=round((datetime.datetime.fromisoformat(end['finished'])-datetime.datetime.fromisoformat(end['started'])).total_seconds(),4))
    if role=='W':
        source_prompt=read(r/'step001/request.json')['messages'][0]['content']
        drafts={k:read(RUN/tag/'H'/k/'final.json') for k in ORDER[tag]}
        for key,draft in drafts.items():
            if draft['status']=='done' and len(draft['delivery'])>40:
                need((draft['delivery'] in source_prompt)==(m==key),'wrong handoff')
            if len(draft['notes'])>50 and draft['notes'] not in draft['delivery']:
                need(draft['notes'] not in source_prompt,'private notes in execution')
    return result,dict(exposures=exposures,intervals=timestamps,sources=sorted(seenfiles),thread_hashes=cuids)
identity_cached=read(QC/'preflight.json')['identity']['client']
def blind_id(tag,role,m):return read(LOCK)['private'][tag][role][m]
def raw_rating(tag,role,m,j):
    return read(JUDGE/tag/role/blind_id(tag,role,m)/j/'rating.json')
def code(row,k):
    return row[k]['semantic']+'/'+row[k]['trace']
def goodval(x):return x=='ok/supported'
def oks(r,role):
    return not r.get("empty") and all(goodval(code(r,k)) for k in keys(role)) and not r['critical']
def keys(role):return 'ABCDE' if role=='H' else '1234'
def flags(r,role):
    if r.get('empty'):return 'empty'
    return ' '.join([k+' '+code(r,k) for k in keys(role) if not goodval(code(r,k))]+['严重 '+i for i in r['critical']]) or '通过'
def judge_cost(tag):
    bills=[read(p) for p in (JUDGE/tag).rglob('usage.json')]
    return {**{k:round(sum(b[k]for b in bills),4) for k in ('input','output','wall','retries','cached','reason')},'requests':len(bills),'total':sum(b['input']+b['output'] for b in bills)}
def together(rows):
    fields=['input','output','reason','cached','total','steps','wall','retries','n_commands','n_folded','archive_page_bytes','redelivery_bytes']
    return dict(**{k:round(sum(r[k] for r in rows),4) for k in fields},sessions=len(rows),submitted=sum(r['status']=='done' for r in rows),
                peak_chars=max(r['max_chars'] for r in rows),peak_input=max(r['max_input']for r in rows))
def dump(path,body,offline=False):
    if not offline and not path.exists():
        path.parent.mkdir(exist_ok=True,parents=True)
        path.open('x',encoding='utf8').write(body)
    need(path.read_text()==body,path)
def technical(tag,offline):
    rows=[];uu=[];intervals=[];data={}
    for role in 'HW':
        for m in ('FSLR' if role=='H' else 'FSLRN'):
            k=role+m
            row,extra=per_session(tag,role,m)
            data[k]=extra
            uu+=extra['thread_hashes'];intervals+=extra['intervals']
            rows.append(row)
    cc=peak=0
    for _,inc in sorted([(a,1) for a,b in intervals]+[(b,-1) for a,b in intervals]):
        cc+=inc;peak=max(peak,cc)
    need(peak<=2,'concurrency')
    need(len(uu)==len(set(uu)),'threads reused')
    rec=dict(tag=tag,totals=together(rows),peak_parallel=peak,rows=rows)
    check_file(REPORT/tag/'cost.json',rec,offline)
    check_file(REPORT/tag/'exposures.json',data,offline)
    print(tag,'technical',rec['totals'])
    return rec
def overview(tag):
    for role in 'HW':
        for m in ('FSLR' if role=='H' else 'FSLRN'):
            f=JUDGE/tag/role/blind_id(tag,role,m)
            if not (f/'b'/'rating.json').exists() or not (f/'a'/'rating.json').exists():continue
            rr=[raw_rating(tag,role,m,j) for j in 'ab']
            print(role+m,'|'.join(flags(r,role)[:130] for r in rr))
def compare(tag,details=False):
    for role in 'HW':
        for m in ('FSLR' if role=='H' else 'FSLRN'):
            if not (JUDGE/tag/role/blind_id(tag,role,m)/'b'/'rating.json').exists():continue
            for j in 'ab':
                r=raw_rating(tag,role,m,j)
                if r.get('empty'):continue
                for k in keys(role):
                    if not goodval(code(r,k)):print(role+m,j,k,code(r,k),r[k]['why'])
                if r['critical']:print(role+m,j,r['critical'])
                if details and r['caution']:print(role+m,j,r['caution'])
if __name__=='__main__':
    op=sys.argv[1];tag=sys.argv[2]
    if op=='cost':technical(tag,False)
    if op=='verify':technical(tag,True)
    if op=='view':overview(tag)
    if op in ('diff','full'):compare(tag,op=='full')
