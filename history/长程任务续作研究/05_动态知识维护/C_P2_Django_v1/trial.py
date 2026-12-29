"""Frozen run and offline replay, one stage at a time. Requires the same isolated supplier."""
from author import *
from concurrent.futures import ThreadPoolExecutor
import subprocess,experiment
RUN=P/'runs'
def pins():
    assert experiment.fingerprint()==g.read(m.HERE/'lock.json')['settings']
    assert sha(P.parent/'C_P1c_执行_v1/g3.py')==g.read(P.parent/'C_P1c_执行_v1/lock.json')['settings']['pins']['g3.py']
    fixed=['base.py','demo.py','adapters.py','author.py','corpus.py','trial.py','assignment.json','plan.md','demo/check.json','pretest.json']
    for folder in ['vendor','sources','inputs','hidden','meter_cache']:
        fixed.extend(str(p.relative_to(P))for p in (P/folder).rglob('*') if p.is_file() and p.name!='.DS_Store' and '__pycache__'not in p.parts)
    return dict(sources={k:sha(P/k)for k in sorted(fixed)},prior=sha(m.HERE/'lock.json'),g3=sha(P.parent/'C_P1c_执行_v1/g3.py'),model=ident(),counter=tiktoken.__version__,order=ORDER)
def cap(bills):return sum(b['input']+b['output']for b in bills)
def runone(i,arm,live):
    home=RUN/f'T{i}'/arm
    box=g.read(P/'inputs'/f'T{i}.json')
    parent=RUN/'T1'/arm/'result.json'
    old=g.read(parent)['state']if i>1 else None
    bills=[];logs=[]
    start=time.monotonic()
    marker=home/'begin.json'
    if live and not marker.exists():g.put(marker,dict(utc=g.utc(),lock=sha(P/'lock.json')))
    assert g.read(marker)['lock']==sha(P/'lock.json')
    def ask(name,prompt,schema):
        if cap(bills)>=128000:raise Invalid('budget')
        if live:print(i,arm,name,'prompt',count(prompt),flush=True)
        raw=call(home/name,prompt,schema,live,bills)
        if live:print(i,arm,name,'billed',cap(bills),flush=True)
        assert bills[-1]['window']==475000
        if cap(bills)>128000:raise Invalid('budget')
        return json.loads(raw)if schema is not None else raw
    st=None;issue='';ans=None;packlen=None;outlen=None
    try:
        if arm=='G0':st=original(i,box,old,ask)
        elif arm=='B4':st=author(box,old,ask)
        else:st=regular(arm,box,old,ask)
        pkt=st['packet']
        assert pkt['goal']==box['goal'] and pkt['scope']==box['scope']
        packlen=count(dict(note=pkt['note'],docs=pkt['docs']))
        if st['hold']:issue='hold'
        elif packlen>16384:issue='over_packet'
        else:
            ans=ask('reader',WRITER+'\n'+g.fmt(pkt),WRITE)
            outlen=count(ans)
            if outlen>4096:issue='over_output'
            elif not ans['body'].strip():issue='empty'
            elif arm=='G0':commit_original(i,st,ans)
    except Invalid as e:issue=str(e)
    result=dict(stage=i,method=arm,lock=sha(P/'lock.json'),box=sha(P/'inputs'/f'T{i}.json'),parent=sha(parent)if i>1 else None,
        prev_hash=g.sha(g.fmt(old)),state=st,answer=ans,issue=issue,packet_tokens=packlen,body_tokens=outlen,bills=bills,total=cap(bills))
    stable(home/'result.json',result,live)
    if live:
        if not (home/'time.json').exists():g.put(home/'time.json',dict(utc=g.utc(),elapsed=time.monotonic()-start,
            process_peak_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        print('finished',i,arm,issue or 'submitted',cap(bills),packlen,outlen,flush=True)
    return result
def stage(i,live):
    assert i in (1,2)
    assert pins()==g.read(P/'lock.json')['pins']
    if i==2:
        check=g.read(P/'approved_1.json')
        assert check['ok'] and all(sha(P/name)==v for name,v in check['files'].items())
        for arm in ORDER:assert g.read(RUN/'T1'/arm/'result.json')['state'] is not None
    if live:g.install()
    queue=ORDER[i-1:]+ORDER[:i-1]
    with ThreadPoolExecutor(max_workers=2 if live else 1)as pool:
        list(pool.map(lambda a:runone(i,a,live),queue))
def pretest(live):
    from corpus import init
    from demo import demo
    init(False);demo(False)
    for fn,r in g.read(P/'vendor/STATEMEM.lock.json')['files'].items():assert sha(P/'vendor'/fn)==r['sha256']
    for i in [1,2]:
        box=g.read(P/'inputs'/f'T{i}.json')
        for batch in pack(box['docs']):
            text=''.join(v['text'] for v in batch)
            assert ''.join(chunks(text))==text and all(len(x)<=500 for x in chunks(text))
        assert all(x['id'].startswith(str(i))for x in box['raw']+box['docs'])
    def simulate(name,prompt,schema):
        if name.startswith('encode'):return '{"add":[],"supersede":[]}'
        if schema==g.EXTRACT:
            ids=[d['id'] for d in json.loads(prompt.split('\n')[-1])['新增']]
            return dict(items=[dict(id=k,topic='x',scope='通用') for k in ids],links=[],needed=ids[:1])
        if 'items'in schema['properties']:return dict(read=[],items=[dict(key='1',policy=[],evidence=[['1D01a']],context=[])])
        row=dict(note='x',read=[],selected=['1D01a'])
        if 'state' in schema['properties']:
            if schema['properties']['state']==m.SCHEMAS['G2']:row['state']=[dict(key='1',action='x',groups=[['1D01a']],ban=[],why='x',watch='x')]
            else:row['state']=[]
        return row
    for arm in ORDER:
        old=None
        for i in (1,2):
            b=g.read(P/'inputs'/f'T{i}.json')
            if arm=='B4':old=author(b,old,simulate)
            elif arm=='G0':old=original(i,b,old,simulate)
            else:old=regular(arm,b,old,simulate)
            assert old['packet']['goal']==b['goal'] and old['packet']['docs']
    out=dict(model=ident(),checks=['demo','two-step adapters','tiktoken','stored source hashes','500-char turns','T1/T2 inputs'])
    stable(P/'pretest.json',out,live)
if __name__=='__main__':
    assert __debug__
    mode=sys.argv[1]
    if mode=='freeze':
        assert not RUN.exists()
        pretest(True)
        g.put(P/'lock.json',dict(utc=g.utc(),pins=pins()))
        print(sha(P/'lock.json'))
    elif mode=='test':pretest(False)
    else:
        assert mode in ('live','replay')
        stage(int(sys.argv[2]),mode=='live')
