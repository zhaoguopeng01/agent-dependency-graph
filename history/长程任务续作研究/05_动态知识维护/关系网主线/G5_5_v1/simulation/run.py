"""Read-only unless --record is explicitly supplied. Standard library, Python 3.12."""
import ast,csv,io,json,random,statistics,sys,time,tracemalloc
from pathlib import Path
from hashlib import sha256
from copy import deepcopy
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
sys.path.insert(0,str(HERE))
from simulation import Board,Cache,MODES,event,enc,fp,need

PINS={
'G5_1_Codex真实采纳_v3/task.py':'03a1b40b78f697ff7aaaeb3c08abb2cefe7da281af5dd896b95f1eb3cfa9146d',
'G5_1_Codex真实采纳_v3/records/run1_a.json':'c98f73c31f60c9ae20f6d5b1e626bd3a26191e0913646e797c1c0573b4609be7',
'G5_2_真实采纳补验_v1/recovery/live/runA1/A.json':'185b19cc4b17e718c4650c57fb898a2bfe5596a68125f0f95c85eea0cfba9687',
'G5_3_v1/evidence/cost.json':'975bf6864b9befc921af5a3dd1fd26c70f668ebc25abbfab2a2373da7f868f1b',
'G5_3_研究副本_r1/ops/evidence.json':'8063c62ab33e6ec779ad20ed043bc5b11cb18abad511a3b32517e8f8753dc07a',
}

def check_raises(fn,reason):
    try:fn()
    except ValueError:return
    raise AssertionError(reason)

def history():
    inp=[]
    for rel,h in PINS.items():
        b=(BASE/rel).read_bytes()
        need(sha256(b).hexdigest()==h,'changed history: '+rel)
        inp.append(b)
    rules=ast.literal_eval(next(n.value for n in ast.parse(inp[0].decode()).body
         if isinstance(n,ast.Assign) and n.targets[0].id=='RULES'))
    plugin,tag,cost,ops=map(json.loads,inp[1:])
    sources={'plugin':[],'tag':[],'study':ops['releases']}
    reference={'plugin':[],'tag':[],'study':[]}
    def action(x):return dict(action=x['action'],songCount=x['songCount'])
    for row in plugin['actions']:
        if row['tool']=='read_public':
            docs={k:v for k,v in row['receipt']['material'].items() if k not in ('TASK_QUEUE.md','previous_submissions')}
            docs['archive/operations.md']=rules['plugin']+'\n'
            sources['plugin'].append(docs)
        elif row['tool']=='submit_revision':reference['plugin'].append(action(row['args']))
    for row in tag['dynamic']:
        if row['tool']=='read_public' and row['args']['files']==['*']:
            docs=row['result']['material']
            need(len(sources['tag'])+1==row['issued'],'tag sequence')
            need({k:sha256(v.encode()).hexdigest() for k,v in docs.items()}==tag['published'][row['issued']]['manifest'],'tag pins')
            sources['tag'].append(docs)
    reference['tag']=[action(r) for r in tag['records']]
    for name,n in [('tag',5),('plugin',4)]:
        prior=cost['cost'][name]['profiles']['new_next']['periods']
        need(n==len(prior)==len(sources[name])==len(reference[name]),'missing phase')
        for files,row in zip(sources[name],prior,strict=True):
            need(fp(files)==row['reconstructed'],'archived material mismatch')
    for release,frame in zip(ops['releases'],ops['trials']['full']['stages'],strict=True):
        outputs=frame['outputs']
        decision=outputs['work/notice.md'].split(': ')[1].split()[0]
        recall=float(outputs['work/main.csv'].strip().split(',')[-1])
        cohort=next(x['cohort'] for x in csv.DictReader(io.StringIO(release['inputs/design.csv'])) if x['id']=='main')
        reference['study'].append(dict(action=[decision],cohort=cohort,recall=recall))
    need(reference['study'][4]['cohort']!=reference['study'][5]['cohort']
        and reference['study'][4]['recall']==reference['study'][5]['recall']==73
        and reference['study'][6]['recall']==82,'wrong historical transfer')
    return sources,reference

def view():
    return dict(scope='private',purpose='current',reader='one',permission=True,rule=1,constraints='temporary',
                notices=[],window='now',drafts={'brief':'v1','note':'n1'},
                facts={k:dict(visible=True,valid=True,purpose='current',rev='v1') for k in ('main','alt','shared','other')})

def issues():
    checks=[]
    def verify(label,condition):
        need(condition,label);checks.append(label)
    b=Board();v=view();b.publish(1,v)
    args=('brief','v1','sentence-1','current','delta-1',[['main','shared'],['alt','shared']])
    i=b.add(*args)
    j=b.add('brief','v1','sentence-2','current','delta-1',[['other']])
    k=b.add('brief','v1','sentence-1','current','delta-2',[['other']])
    verify('atomic-separation',len({i,j,k})==3)
    check_raises(lambda:b.add(*args[:-1],[['other']]),'changed basis')
    t=b.request(i);verify('read-only',not b.current(i))
    fake=deepcopy(t);fake['check']['live']=[]
    verify('modified-review-rejected',not b.finish(fake,'registered-fixture'))
    verify('model-opinion-never-closes',not b.finish(t,'model'))
    verify('unknown-role-does-not-close',not b.finish(t,'writer'))
    verify('single-item-close',b.finish(t,'registered-fixture') and b.current(i) and not b.current(j) and not b.current(k))
    verify('closed-ticket-not-reusable',not b.finish(t,'registered-fixture'))
    verify('duplicate-amendment-idempotent',b.add(*args)==i and b.request(i) is None)
    b.publish(2,v)
    verify('unchanged-no-rereview',b.current(i) and b.request(i) is None)
    t=b.request(j)
    v['facts']['main']['valid']=False;v['facts']['main']['rev']='v2'
    b.publish(3,v)
    verify('withdraw-primary-reopen',not b.current(i))
    verify('no-stale-inflight',not b.finish(t,'owner-fixture'))
    verify('other-independent',b.finish(b.request(j),'owner-fixture'))
    t=b.request(i)
    verify('alternative-whole-branch',t['check']['live']==[['alt','shared']] and b.finish(t,'registered-fixture'))
    v['facts']['shared']['valid']=False;b.publish(4,v)
    verify('common-condition-lost',not b.current(i) and not b.finish(b.request(i),'registered-fixture') and b.current(j))
    v['facts']['shared']['valid']=True;v['facts']['alt']['valid']=False;b.publish(5,v)
    verify('no-remaining-support',not b.finish(b.request(i),'owner-fixture'))
    v['facts']['alt']['valid']=True;v['facts']['alt']['purpose']='external';b.publish(6,v)
    verify('different-use-denied',not b.finish(b.request(i),'registered-fixture'))
    v['facts']['alt']['purpose']='current';v['facts']['alt']['visible']=False;b.publish(7,v)
    t=b.request(i);verify('revoked-source-hidden','alt' not in t['check']['read'] and not b.finish(t,'registered-fixture'))
    v['facts']['alt']['visible']=True;b.publish(8,v)
    t=b.request(i)
    data,digest=b.save()
    check_raises(lambda:Board.load(data+b' ',digest),'drift')
    b=Board.load(data,digest)
    verify('interrupted-review-ticket-abandoned',not b.finish(t,'owner-fixture'))
    verify('resume-independent-states',not b.current(i) and b.current(j) and not b.current(k))
    verify('new-evidence-reviewed',b.finish(b.request(i),'owner-fixture'))
    v['permission']=False;b.publish(9,v)
    verify('permission-withdrawn',not b.current(i) and not b.current(j) and b.inspect(i)==dict(status='blocked',read=[]))
    v['permission']=True;b.publish(10,v)
    verify('regrant-no-autoapproval',not b.current(i) and b.finish(b.request(i),'owner-fixture'))
    v['notices']=['unknown-new-file'];b.publish(11,v)
    verify('unrelated-name-still-screened',not b.current(i) and not b.finish(b.request(i),'owner-fixture'))
    v['notices']=[];b.publish(12,v)
    verify('reconfirm-after-notice',b.finish(b.request(i),'registered-fixture'))
    v['drafts']['brief']='v2';b.publish(13,v)
    fresh=b.add('brief','v2',*args[2:])
    verify('rewrite-alone-not-resolution',fresh!=i and b.inspect(i)['status']=='superseded' and
           not b.current(fresh) and not b.current(i) and not b.current(k))
    verify('new-version-fixed-scope-only',b.finish(b.request(fresh),'owner-fixture') and not b.current(i))
    check_raises(lambda:b.publish(15,v),'missing stage')
    verify('missing-stage-rejected',b.state['epoch']==13)
    verify('gap-halts-until-filled',not b.current(fresh) and b.inspect(fresh)['status']=='gap')
    b.publish(14,dict(v,notices=['late-revocation']))
    b.publish(15,v)
    verify('middle-change-cannot-disappear',not b.current(fresh))
    return dict(cases=checks,events=b.state['journal'],state_bytes=len(b.save()[0]))

def cache_tests():
    checks=[]
    def verify(label,condition):need(condition,label);checks.append(label)
    c=Cache('decision');base={'east':'73','west':'73','source':'west','notes':'none'}
    def step(n,docs=None,seen=None,**kw):return c.step(event(n,'test',base if docs is None else docs,**kw),seen)
    a=step(1);b=step(2)
    verify('identical-content-reuse',not b['body'] and c.meter['hits']==1)
    b['value']['value']=0;b['proof']['east']='corrupt'
    x=step(3,seen={})
    verify('lost-visibility-full-resend',x['body']==base and x['value']==a['value'] and x['proof']==a['proof'])
    x=step(4,seen={**base,'west':'FAKE'})
    verify('partial-or-stale-body-resent',x['body']=={'west':'73'})
    base['source']='east'
    x=step(5);verify('equal-value-rebound',x['value']==a['value'] and 'east' in x['proof'] and 'west' not in x['proof'])
    base['west']='81';h=c.meter['hits'];x=step(6)
    verify('former-source-no-action',x['value']==a['value'] and c.meter['hits']==h+1)
    base['east']='82'
    x=step(7);verify('current-source-action',x['value']['action']==['allow'] and x['body']=={'east':'82'})
    x=step(8,version={'east':2});verify('same-text-new-version',x['body']=={'east':'82'} and c.meter['hits']==h+1)
    x=step(9,{**base,'new-announcement':'Stop activity'})
    verify('new-file-no-link',x['status']=='pending-new-source' and x['value'] is None and c.state['slot'] is None)
    step(10)
    x=step(12)
    verify('gap-full-rescan',c.meter['gaps']==1 and x['body']==base and c.meter['hits']==h+1)
    x=step(13,grant=False)
    verify('revoked-no-disclosure',not x['body'] and x['status']=='blocked' and not c.state['current'] and not c.state['slot'])
    x=step(14);verify('regrant-cold',x['body']==base)
    x=step(15,purpose='external');verify('external-restricted',x['status']=='blocked' and not x['body'])
    step(16);hits=c.meter['hits']
    for n,key in enumerate(['scope','reader','acl','purpose','constraints','conditions','rule'],17):
        x=step(n,**{key:'alternate'})
        verify(key+'-mismatch-no-reuse',c.meter['hits']==hits)
    x=step(24,clear=True);verify('context-compression-cold',x['body']==base)
    data,sig=c.save()
    check_raises(lambda:Cache.load('decision',data+b' ',sig),'changed archive')
    c=Cache.load('decision',data,sig);x=step(25)
    verify('interrupted-recover-full',x['body']==base and not c.meter['hits'])
    long={**base,'notes':('测试🔍\n'*900)}
    x=step(26,long)
    verify('long-source-whole',len(x['body']['notes'].encode())>8192 and x['body']['notes']==long['notes'])
    x=step(27,long);verify('long-reuse-complete',not x['body'])
    x=step(28,long,seen={**long,'notes':long['notes'][:100]})
    verify('long-partial-retransmit',x['body']=={'notes':long['notes']})
    v={k:29 for k in long};x=step(29,long,version=v)
    verify('full-revision-all-sources',x['body']==long)
    for key in ['purpose','scope','reader','acl','rule','constraints','conditions']:
        w=Cache('decision')
        w.step(event(1,'test',base))
        w.step(event(2,'test',base,**{key:'changed'}))
        verify('isolated-'+key,w.meter['hits']==0 and w.meter['evaluations']==2)
    cold=Cache('decision')
    cold.step(event(1,'test',base))
    reused=cold.step(event(3,'test',base))
    verify('unchanged-after-skipped-no-hit',not cold.meter['hits'] and reused['body']==base)
    return checks

def fixtures():
    docs,refs=history()
    sets={}
    def add(name,job,frames,answers,**kw):
        need(len(frames)==len(answers),'size')
        ev=[event(n,job,d,**kw) for n,d in enumerate(frames,1)]
        sets[name]=(ev,answers)
    for job in docs:
        add(job,job,docs[job],refs[job])
    # Same public documents with repeats, reseals and changes, not more real runs.
    seq=[(x,r) for x,r in zip(docs['tag'],refs['tag']) for _ in range(3)]
    add('tag_x3','tag',[x for x,_ in seq],[r for _,r in seq])
    add('tag_cold','tag',docs['tag'],refs['tag'],clear=True)
    set2=[{**x,'note.txt':x['note.txt']+'\n'+('测试🔍\n'*900)} for x in docs['tag']]
    add('long','tag',set2,refs['tag'])
    add('revised','tag',set2,refs['tag'])
    for e in sets['revised'][0]:
        e['version']={p:e['epoch'] for p in e['docs']}
    return sets

def sequence(mode,frames):
    begin=time.perf_counter_ns()
    cache=Cache(mode)
    outputs=[]
    for e in frames:
        before=cache.meter['hits']
        z=cache.step(e)
        need(z['status']=='current' and cache.state['current']==e['docs'],'empty or old body')
        outputs.append(dict(epoch=e['epoch'],value=z['value'],proof=z['proof'],hit=cache.meter['hits']>before,
                            resent=sorted(z['body']),reply=len(enc(z)),body=sum(len(t.encode()) for t in z['body'].values())))
    return dict(rows=outputs,cost=dict(cache.meter),time={**dict(cache.ns), 'overall':time.perf_counter_ns()-begin})

def runall():
    sets=fixtures()
    core=dict(pins=PINS,simulation_only=True,checks5=issues(),checks6=cache_tests(),tests={})
    for name,(frames,expected) in sets.items():
        records={m:sequence(m,frames) for m in MODES}
        for mode,record in records.items():
            record.pop('time')
            for row,answer,original in zip(record['rows'],expected,records['full']['rows'],strict=True):
                need(row['value']==answer,'action drift '+name+' '+str(row['epoch']))
                need(row['proof']==original['proof'],'support drift')
            if name=='study':
                need(record['rows'][5]['proof']!=record['rows'][4]['proof'],'unchanged provenance')
                need(not record['rows'][5]['hit'],'stale reuse')
        core['tests'][name]=records
    return core

def performance(repeats=7):
    sets=fixtures()
    keys=[(name,mode) for name in sets for mode in MODES]
    measurements={name:{mode:[] for mode in MODES} for name in sets}
    random.Random(55).shuffle(keys)
    for name,mode in keys:sequence(mode,sets[name][0])
    for turn in range(repeats):
        random.Random(55+turn).shuffle(keys)
        for name,mode in keys:
            measurements[name][mode].append(sequence(mode,sets[name][0])['time'])
    med={}
    for name,mode in keys:
        vals=measurements[name][mode]
        perf={k:round(statistics.median([r[k] for r in vals])/1000,2) for k in vals[0]}
        tracemalloc.start()
        sequence(mode,sets[name][0])
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        med.setdefault(name,{})[mode]=dict(median_us=perf,peak_py_bytes=peak)
    return dict(interpreter=sys.version,rounds=repeats,results=med,raw_ns=measurements)

def main():
    need(sys.flags.isolated and sys.dont_write_bytecode and sys.flags.no_site,'use Python -I -B -S')
    need(sys.argv[1:] in (['--record'],['--check'],['--timing']),'specify --record, --check or --timing')
    mode=sys.argv[1]
    core=runall()
    if mode=='--timing':
        print(json.dumps(performance()['results'],ensure_ascii=False,indent=1));return
    path=HERE/'records.json'
    times=HERE/'timings.json'
    if mode=='--record':
        need(not path.exists() and not times.exists(),'do not overwrite')
        stats=performance()
        for p,data in [(path,core),(times,stats)]:
            with p.open('x',encoding='utf8') as out:out.write(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=1)+'\n')
    else:
        need(core==json.loads(path.read_bytes()),'changed result')
        timing=json.loads(times.read_bytes())
        need(set(timing['results'])==set(core['tests']),'timing layout')
        for name,table in timing['results'].items():
            for arm,value in table.items():
                raw=timing['raw_ns'][name][arm]
                need(len(raw)==timing['rounds'] and all(value['median_us'][k]==round(statistics.median([r[k] for r in raw])/1000,2)
                     for k in raw[0]),'timing drift')
    print('PASS simulated board',len(core['checks5']['cases']),'cache',len(core['checks6']),
          'historical and stress input steps',sum(len(v['full']['rows']) for v in core['tests'].values()),
          'modes',len(MODES),'no operational changes')

if __name__=='__main__':main()
