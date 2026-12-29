"""The sealed feedback controller with only two path changes in step()."""
from pathlib import Path
import sys,inspect,subprocess
HERE=Path(__file__).resolve().parent
V2=HERE.parent/'C_P2_Django_feedback_v2'
sys.path.insert(0,str(V2))
import feedback_run as old
from feedback_run import *
import corpus
ROOT=HERE
RUN=ROOT/'runs'
LOCK=ROOT/'lock.json'
def step(i,a,live):
    home=RUN/f'T{i}'/a
    rfile=home/'result.json'
    base=ROOT/'inputs'/f'T{i}.json'
    b=g.read(base)
    parent=V2/'runs/T2'/a/'result.json'
    prev=None if i==1 else g.read(parent)['state']
    prevhash=h(prev)
    ledger=meter((prev or {}).get('archive',[])+b['raw']+b['docs'])
    bills=[];flows=[];log=[];first=None;st=None;msg=None;issue='';schema0=None;feedback=None;selection=None
    init=home/'begin.json'
    if live and not init.exists():g.put(init,dict(utc=g.utc(),lock=sha(LOCK),parent=prevhash))
    assert g.read(init)['lock']==sha(LOCK)and g.read(init)['parent']==prevhash
    def request(part,prompt,schema):
        spent=cap(bills)
        n=count(prompt)
        flows.append(dict(step=part,before=spent,text_tokens=n,remaining_before=BUD-spent,projected_min=spent+n))
        if impossible(spent,n):
            flows[-1]['not_sent']=True
            raise Limit('input_budget')
        if live:print(i,a,part,n,'spent',spent,flush=True)
        raw=v.call(home/part,prompt,schema,live,bills)
        flows[-1]['after']=cap(bills)
        if live:print(i,a,part,'used',cap(bills),flush=True)
        assert bills[-1]['window']==475000
        if cap(bills)>BUD and part!='reader':raise Limit('budget')
        return json.loads(raw)if schema is not None else raw
    def ask(part,prompt,schema):
        nonlocal schema0
        if part.startswith('encode'):p=prompt
        else:
            assert part in ('maintain','reread')
            p=aid(part,prompt,ledger,cap(bills))
            schema0=schema
        raw=request(part,p,schema)
        log.append((part,copy.deepcopy(raw)))
        return raw
    try:
        first=native(a,b,prev,ask)
        st=first
        f=measure(first['packet'])
        feedback=dict(initial=f,after_initial=BUD-cap(bills),reselect=f['remaining']<0)
        if f['remaining']<0:
            try:
                selection=request('reselect',offer(a,b,first,log[-1][1],ledger,cap(bills)),schema0)
                if selection['read']:issue='invalid_reselect'
                else:st=revise(a,b,prev,log,selection)
            except Limit:
                raise
        if not issue:
            if st['hold']:issue='hold'
            elif cost(st['packet'])>PACK:issue='over_packet'
            else:
                msg=request('reader',v.WRITER+'\n'+g.fmt(st['packet']),v.WRITE)
                if cap(bills)>BUD:issue='budget'
                elif count(msg)>OUT:issue='over_output'
                elif not msg['body'].strip():issue='empty'
    except Limit as exc:issue=str(exc)
    assert prevhash==h(prev)
    res=dict(stage=i,method=a,model=ident(),lock=sha(LOCK),box=sha(base),parent=sha(parent)if prev else None,
        prev_hash=prevhash,state=st,initial_packet=first['packet']if first else None,feedback=feedback,
        first_selection=log[-1][1] if first else None,reselection=selection,answer=msg,issue=issue,
        final=measure(st['packet'])if st else None,body_tokens=count(msg)if msg else None,
        requests=flows,bills=bills,total=cap(bills))
    stable(rfile,res,live)
    if live:print('DONE',i,a,issue or 'submitted',res['total'],res['final']and res['final']['tokens'],res['body_tokens'],flush=True)
    return res
def build(i):
    h=ROOT/'sources'/f'T{i}'
    manifest=g.read(h/'manifest.json')
    assert manifest['tag']=='5.1' and i==3
    date=manifest['cutoff']
    pages=[];raw=[];meta={}
    def key(d):return (d['release_date']if d.get('release_date') and d['path'].count('.')==3 else date,d['path'])
    for n,d in enumerate(sorted(manifest['files'],key=key),1):
        p=h/d['path']
        assert sha(p)==d['sha256']
        s=p.read_text()
        lines=s.splitlines(True)
        path=d['path'][5:-4]
        label=f"{manifest['tag']}/{d['path']}"
        ref=f'{i}F{n:02}'
        raw.append(dict(id=ref,file=label,role='一手材料',text=s))
        meta[ref]=dict(loc=d['path'],date=key(d)[0],src=ref,tag=manifest['tag'],words=count(s))
        for k,chunk in enumerate(corpus.excerpts(path,lines),1):
            eid=f'{i}D{n:02}'+chr(96+k)
            pages.append(dict(id=eid,file=label+'#'+str(k),role='一手材料',text=chunk))
            meta[eid]=dict(loc=d['path'],date=key(d)[0],src=ref,tag=manifest['tag'],words=count(chunk))
    return dict(date=date,goal=g.read(ROOT/'assignment.json'),scope='内部',docs=pages,raw=raw,meta=meta)
def originals():
    return [g.read(V1/f'inputs/T{i}.json') for i in [1,2]]+[g.read(ROOT/'inputs/T3.json')]
def sealed(base):
    lines=(base/'SHA256SUMS').read_text().splitlines()
    for line in lines:
        digest,f=line.split('  ',1)
        assert sha(base/f)==digest,f
    return len(lines)
def prereq():
    old.check_lock()
    assert [BUD,PACK,OUT]==[128000,16384,4096]
    src=inspect.getsource(old.step)
    assert inspect.getsource(step)==src.replace("base=V1/'inputs'","base=ROOT/'inputs'").replace("parent=RUN/'T1'","parent=V2/'runs/T2'")
    for i in (1,2):
        z=g.read(V2/f'signed_{i}.json')
        assert z['pass_integrity']and all(sha(V2/k)==q for k,q in z['files'].items())
    parents={}
    for a in ARMS:
        f1=V2/'runs/T1'/a/'result.json'
        f2=V2/'runs/T2'/a/'result.json'
        p=g.read(f2)
        assert not p['issue']and p['prev_hash']==h(g.read(f1)['state'])and p['parent']==sha(f1)
        assert p['method']==a and p['state'] and p['stage']==2
        parents[a]=[sha(f1),sha(f2),h(p['state'])]
    return parents
def pins3():
    paths=['t3_run.py','protocol.md','review.md','assignment.json','inputs/T3.json','qualification.json','sources/freeze.py']
    for folder in ['hidden','sources/T3']:
        paths+=[str(p.relative_to(ROOT))for p in (ROOT/folder).rglob('*')if p.is_file()and p.name!='.DS_Store']
    return dict(parents=prereq(),files={k:sha(ROOT/k)for k in sorted(paths)},
        model=ident(),old=sha(V2/'SHA256SUMS'),v1=sha(V1/'SHA256SUMS'),order=ARMS[2:]+ARMS[:2],limits=[BUD,PACK,OUT])
def tests(save):
    subprocess.run([sys.executable,'-B',str(ROOT/'sources/freeze.py')],check=True)
    box=build(3)
    assert box==g.read(ROOT/'inputs/T3.json')
    assert box['date']=='2024-08-07'
    snapshots=originals()
    hist=sum([x['raw']+x['docs']for x in snapshots[:2]],[])
    assert len(meter(hist+box['raw']+box['docs']))==len(hist+box['raw']+box['docs'])
    stats={}
    for a in ARMS:
        prev=g.read(V2/'runs/T2'/a/'result.json')['state']
        before=h(prev)
        assert hist==prev['archive']
        def dummy(part,prompt,schema):
            if part.startswith('encode'):return '{"add":[],"supersede":[]}'
            if a=='G3':return dict(read=[],items=[dict(key='01',policy=[],evidence=[['3D01a']],context=[])])
            z=dict(read=[],note='',selected=['3D01a'])
            if a=='G2':z.update(state=[dict(key='demo',action='example',groups=[['3D01a']],ban=[],why='example',watch='')])
            if a=='B3':z.update(state=[])
            return z
        s=native(a,box,prev,dummy)
        assert h(prev)==before and s['archive']==hist+box['raw']+box['docs']
        assert measure(s['packet'])['ids']==['3D01a']
        stats[a]=dict(history=before,catalog=len(s['archive']),prior_count=len(prev['archive']))
    out=dict(versions={d.name:sealed(d)for d in [V2,V1]},parents=prereq(),checks=stats,
        current_F=len(box['raw']),current_D=len(box['docs']),raw=count(box['raw']),view=count(box['docs']),
        cumulative_raw=count(sum([z['raw']for z in snapshots],[])),batch_sizes=[count(b)for b in v.pack(box['docs'])])
    stable(ROOT/'qualification.json',out,save)
    print('T3',out['current_F'],out['current_D'],out['raw'],out['view'],out['cumulative_raw'],out['batch_sizes'])
def stage3(live):
    assert __debug__ and g.read(LOCK)['pins']==pins3()
    if live:g.install()
    with ThreadPoolExecutor(max_workers=2 if live else 1) as pool:
        return list(pool.map(lambda a:step(3,a,live),ARMS[2:]+ARMS[:2]))
if __name__=='__main__':
    mode=sys.argv[1]
    assert mode in ['test','freeze','live','replay']
    if mode in ['live','replay']:stage3(mode=='live')
    else:
        if mode=='freeze':assert not RUN.exists() and not LOCK.exists() and all((ROOT/f'hidden/ref_{j}.md').exists()for j in ['a','b'])
        tests(not(ROOT/'qualification.json').exists())
        if mode=='freeze':
            g.put(LOCK,dict(utc=g.utc(),pins=pins3()))
            print('LOCK',sha(LOCK))
