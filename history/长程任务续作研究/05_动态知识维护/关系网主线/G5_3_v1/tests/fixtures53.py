"""Local, immutable past examples. No imports from here in the runtime."""
import ast, tempfile
from contextlib import contextmanager
from pathlib import Path
from copy import deepcopy
from inherit53 import BASE,V3,SUP,sha,read
from g53 import G52,Policy,HIST,PUBLIC_RULES,FileWatch,fp,Run,fmt,bind_current
from business import frames,prompt
from watch52 import digest_map

EXTRA={'pair02_A':'proof/04/pair02/A.json','runA1':'recovery/live/runA1/A.json','runD1':'recovery/live/runD1/D.json'}
def public(track,i,*,inline=False):
    out={k:v for k,v in frames(track)[i-1].items() if v is not None}
    return out if inline else {HIST:PUBLIC_RULES[track]+'\n',**out}

def history():
    prior=read(BASE/'proof/05/settled/recorded.json')['runs']
    assert len(prior)==6 and 'def user(track):return COMMON+RULES[track]' in (V3/'trial.py').read_text()
    common=ast.literal_eval(next(x.value for x in ast.parse((V3/'task.py').read_text()).body
                    if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)=='COMMON'))
    for name,z in prior.items():
        path=V3/'records'/f'{name}.json'
        d=read(path);t=d['track']
        raw=[e['args'] for e in d['actions'] if e['tool']=='submit_revision']
        bodies=[e['receipt'] for e in d['actions'] if e['tool']=='read_public']
        assert len(raw)==len(frames(t))==len(bodies)==len(z['rows'])
        for i,e in enumerate(bodies,1):
            assert e['revision']==i
            v={k:w for k,w in e['material'].items() if k not in ('TASK_QUEUE.md','previous_submissions')}
            if v.get('actor.txt')=='missing':v.pop('actor.txt')
            assert v==public(t,i,inline=True)
            item=z['rows'][i-1]
            assert item['actual']==raw[i-1] and item['raw_hash']==fp(raw[i-1])
        yield dict(name=name,group='v3',path=sha(path),inline=True,goal=common+PUBLIC_RULES[t],
                   track=t,raw=raw,old=[r['accepted'] for r in z['rows']],correct=[r['correct'] for r in z['rows']])
    for name,p in EXTRA.items():
        path=SUP/p;d=read(path);t=d['track']
        assert t=='tag' and d['origin']==sha(V3/'task.py') and d['task']==prompt(t)
        assert len(d['published'])==6 and [r['phase'] for r in d['published']]==list(range(6))
        for i,e in enumerate(d['published']):
            m=public(t,i) if i else {HIST:PUBLIC_RULES[t]+'\n'}
            assert e['manifest']==digest_map(m)
        n=len(d['records']);assert n==(4 if name=='runD1' else 5)
        assert [x['hash'] for x in d['action_log']]==[fp(x) for x in d['records']]
        yield dict(name=name,group='v25',path=sha(path),inline=False,goal=d['task'],track=t,
                   raw=d['records'],old=[True,True,True,False,True] if name=='pair02_A' else [False]*n,
                   correct=[True]*n)

class Stage:
    def __init__(self,tmp,scope):
        self.root=Path(tmp).resolve()
        self.g=G52(scope=scope)
        self.watch=FileWatch(self.root)
        self.prev={}
    def put(self,i,files):
        for k in self.prev.keys()-files.keys():(self.root/k).unlink()
        for k,v in files.items():
            if self.prev.get(k)!=v:
                target=self.root/k
                assert target.resolve().is_relative_to(self.root)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(v)
        self.prev=deepcopy(files)
        self.watch.sync(self.g,release=i,pins=digest_map(files))
        self.watch.verify(self.g)
        return self.g
@contextmanager
def stage(scope='trial'):
    with tempfile.TemporaryDirectory(prefix='g53_input_',dir='/private/tmp') as tmp:
        yield Stage(tmp,scope)

def legacy(g,t,i,files):
    # Same underlying G5.2 Run used by both original gate and recorded replay.
    src={k:v for k,v in files.items() if not k.endswith('.md')}
    if t=='tag' and 'actor.txt' not in src:
        src['actor.txt']='missing'
        g.file('manifest/actor.txt',fmt(dict(inventory=fp(g.x['heads']['observer']['files']),present=False)))
    previous=sorted((k,d['head']) for k,d in g.x['sources'].items() if k.endswith('.md') and d['active'])
    r=Run(g,t,version='rules-v2-'+fp(previous) if previous else 'rules-v2')
    r.sync(src,i)
    return r
def replay(case,modern):
    rows=[];t=case['track'];cache={}
    with stage(case['name']) as s:
        p=Policy.approved(s.g.scope,t,policy_path=None if case['inline'] else HIST)
        for i,record in enumerate(case['raw'],1):
            m=public(t,i,inline=case['inline'])
            g=s.put(i,m)
            r=(bind_current(g,p,p.pins(),case['goal'],i,cache=cache)[0] if modern else legacy(g,t,i,m))
            c=r.gate.carry(i,include=True)
            state=c['state'] if c else 'initial'
            if c:
                assert not c['can_authorize'] and c['origin']==i-1 and ('record' in c)==c['reusable']
                if c['reusable']:
                    assert c['record']=={k:case['raw'][i-2][k] for k in ('action','songCount')}
            submitted=deepcopy(record)
            result=r.commit(submitted)
            row=g.x['receipts'][result['receipt']]
            assert row['raw']==submitted==record
            try:value=r.gate.read()
            except ValueError:value=None
            assert (value is not None)==result['accepted']
            rows.append(dict(t=i,original=fp(record),at_entry=state,accepted=result['accepted'],
                        content=result['content_ok'],bindings=sorted(result['inputs']),roles=result.get('roles')))
    return rows

