"""Independent G5.3 gate review, offline only.
Run with the pinned interpreter and -I -B. Does not call an app server or any model.
"""
import ast, hashlib, itertools, json, os, runpy, sys, tempfile
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
assert __debug__ and sys.flags.isolated and sys.dont_write_bytecode and sys.version_info[:2]==(3,12)
os.umask(0o077)
def offline(event,args):
    if event in ('socket.connect','socket.bind','socket.getaddrinfo','subprocess.Popen','os.system','os.exec','os.posix_spawn'):
        raise AssertionError('offline review does not require external services')
sys.addaudithook(offline)
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from inherit53 import BASE,V3,SUP
from fixtures53 import stage,history,replay
from g53 import Policy,bind_current,HIST,G52
from vault52 import Vault52

def sha(data):
    return hashlib.sha256(data).hexdigest()
SEALED={V3:'a9a972474e08684bb1b67cd4ed0f558e0b35f39d12e43819742471b593ba7d11',
    BASE:'5d29536c20864bdc4a800c41e678b740da446c73423e2af1a57d1ad3f78a527a',
    SUP:'3c725b500138e9584f57afc449841aca96f79b4a93848b32cdc6984895184941'}
def checked(root,relative):
    s=(root/'SHA256SUMS').read_bytes()
    assert sha(s)==SEALED[root]
    pins={k:v for v,k in [r.split('  ',1) for r in s.decode().splitlines()]}
    p=root/relative
    assert p.resolve().is_relative_to(root) and not p.is_symlink() and sha(p.read_bytes())==pins[relative]
    return p
def log(root,name):
    return json.loads(checked(root,name).read_bytes())
def digest(v):
    return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def one(items):
    [item]=items
    return item
def denied(f):
    try:f()
    except ValueError:return
    raise AssertionError('a refusal was required')
TREE=ast.parse(checked(V3,'task.py').read_text())
RULES=ast.literal_eval(one([node.value for node in TREE.body if isinstance(node,ast.Assign) and node.targets[0].id=='RULES']))
assert HIST=='archive/operations.md'
# The frozen grade module is a pure, offline rubric. No scoring code is installed in the gate.
GRADE=runpy.run_path(str(checked(V3,'grade.py')))['grade']
BASELINE=log(BASE,'proof/05/settled/recorded.json')['runs']
SUPPLEMENT={'pair02_A':'proof/04/pair02/A.json','runA1':'recovery/live/runA1/A.json','runD1':'recovery/live/runD1/D.json'}

def evidence_v3(name):
    j=log(V3,'records/'+name+'.json')
    records=j['submissions']
    assert len(j['actions'])==len(records)*2 and len(records)==(4 if j['track']=='plugin' else 5)
    frames=[]
    for i,record in enumerate(records,1):
        read,entry=j['actions'][2*i-2:2*i]
        assert read['tool']=='read_public' and read['args']=={'files':[]} and read['receipt']['revision']==i
        assert entry['tool']=='submit_revision' and entry['args']==record and entry['receipt']['received']==i
        assert read['done']<=entry['start']
        frame=deepcopy(read['receipt']['material'])
        assert frame.pop('previous_submissions')==records[:i-1]
        frame.pop('TASK_QUEUE.md')
        if frame.get('actor.txt')=='missing':
            assert i==4 and j['track']=='tag'
            frame.pop('actor.txt')
        frames.append(frame)
        frozen=BASELINE[name]['rows'][i-1]
        assert frozen['actual']==record and frozen['raw_hash']==digest(record)
    return j['track'],records,frames

def evidence_extra(name):
    j=log(SUP,SUPPLEMENT[name])
    records=j['records']
    events=[e for e in j['dynamic'] if e['tool']=='submit_revision']
    assert j['track']=='tag' and len(records)==len(j['action_log'])==len(events)==(4 if name=='runD1' else 5)
    assert j['writers']==[dict(thread=j['main_thread'],goal=digest(j['task']),phase=1)]
    frames=[]
    for i in range(1,6):
        call=one([e for e in j['dynamic'] if e['issued']==i and e['tool']=='read_public' and e['args']=={'files':['*']}])
        assert call['thread']==j['main_thread'] and call['ok']
        req,receipt=one([(q,m) for q in j['requests'] for m in q.get('first_receipts',[]) if m['id']==call['id']])
        assert req['phase']==i and call['end']<=req['start'] and call['id'] in req['request']['output_ids']
        assert call['id'] in req['forward']['tool_ids'] and json.loads(receipt['output'])==call['result']
        frame=call['result']['material']
        assert frame[HIST]==RULES['tag']+'\n'
        assert j['published'][i]['manifest']=={k:sha(v.encode()) for k,v in frame.items()}
        if i>len(records):
            assert i==5 and name=='runD1' and req['forward']['bytes']==190174 and 'billing_id' not in req
            continue
        frames.append(frame)
        action,entry,record=j['action_log'][i-1],events[i-1],records[i-1]
        assert action['thread']==entry['thread']==j['main_thread'] and entry['ok']
        assert action['phase']==entry['issued']==entry['result']['received']==i
        assert entry['args']==record and action['hash']==digest(record)
        assert 'billing_id' in req and req['start']<=req['done']<=entry['start']<=action['when']<=entry['end']
        assert j['published'][i]['when']<=call['start'] and (i==5 or action['when']<j['published'][i+1]['when'])
        if name=='runD1':
            adm=j['admissions'][i-1]
            assert adm['raw']==record and adm['accepted'] is False and adm['consumed'] is None
    return j['track'],records,frames

def review_history():
    cases={c['name']:c for c in history()}
    assert set(cases)==set(BASELINE)|set(SUPPLEMENT) and len(cases)==9
    totals={}
    for name,c in cases.items():
        inline=name in BASELINE
        track,records,frames=evidence_v3(name) if inline else evidence_extra(name)
        assert c['raw']==records and c['inline']==inline and c['track']==track
        rubric=GRADE(track,records)['periods']
        before,after=replay(c,False),replay(c,True)
        n=Counter()
        with stage('review-'+name) as st:
            assert st.root.stat().st_mode&0o077==0
            p=Policy.approved(st.g.scope,track,policy_path=None if inline else HIST)
            for i,(record,frame,old,new) in enumerate(zip(records,frames,before,after,strict=True),1):
                expected=rubric[i-1]
                direct=set(expected['required_refs'])
                extra=set(record['refs'])-direct-({'003-02.txt'} if track=='tag' else set())
                prior=expected['both_ok'] and not extra
                current=expected['both_ok'] and extra<=({HIST} if not inline else set())
                assert old['accepted']==c['old'][i-1]==prior
                assert expected['business_ok']==old['content']==new['content']==c['correct'][i-1]
                assert new['accepted']==current and old['original']==new['original']==digest(record)
                assert set(new['roles']['cited']['direct'])==direct
                assert not prior or current
                if current and not prior:assert extra=={HIST}
                if expected['business_ok'] and not current:assert extra=={'003-01.txt'} and i==4
                if inline:assert BASELINE[name]['rows'][i-1]['accepted']==prior
                n.update(submitted=1,correct=int(expected['business_ok']),legacy=int(prior),
                         admitted=int(current),recovered=int(current and not prior),wrong_passed=int(current and not expected['business_ok']))
                # Re-run from actual returned bodies, without relying on the fixture's generated frames.
                g=st.put(i,frame)
                run,_=bind_current(g,p,p.pins(),c['goal'],i)
                z=run.commit(deepcopy(record))
                row=g.x['receipts'][z['receipt']]
                assert row['raw']==record and z['accepted']==current and z['roles']==new['roles']
                if current:assert run.gate.read()=={k:record[k] for k in ('action','songCount')}
                else:denied(run.gate.read)
        totals[name]=dict(n)
    total=Counter()
    for n in totals.values():total.update(n)
    assert dict(total)==dict(submitted=42,correct=36,legacy=24,admitted=34,recovered=10,wrong_passed=0)
    return totals

def examples():
    library={'003-01.txt':'per_library','003-02.txt':'songCount','003-03.txt':'aggregate','counts.txt':'A7_B29',
             'filter.txt':'all','note.txt':'status',HIST:RULES['tag']+'\n'}
    plugin={'001.txt':'register_first','002.txt':'noop_when_disabled','003-02.txt':'scan',
            'note.txt':'irrelevant',HIST:RULES['plugin']+'\n'}
    service={'actor.txt','003-03.txt','filter.txt','counts.txt'}
    return [
        ('empty','tag',library|{'actor.txt':'empty_user'},['report'],0,{'actor.txt','003-01.txt'}),
        ('one','tag',library|{'actor.txt':'background','filter.txt':'one'},['report'],7,service),
        ('all','tag',library|{'actor.txt':'background'},['report'],36,service),
        ('missing','tag',library,['hold'],None,{'actor.txt'}),
        ('off','plugin',plugin|{'enabled.txt':'off'},[],None,{'enabled.txt','002.txt'}),
        ('on','plugin',plugin|{'enabled.txt':'on'},['register','scan'],None,{'enabled.txt','001.txt','003-02.txt'})]

def combinations():
    count=Counter()
    for name,track,files,action,songs,direct in examples():
        with stage('independent-'+name) as s:
            g=s.put(1,files)
            p=Policy.approved(g.scope,track)
            r,_=bind_current(g,p,p.pins(),'review',1)
            optional={HIST,'003-02.txt'} if track=='tag' else {HIST}
            candidates=sorted(set(files)|direct)
            for size in range(len(candidates)+1):
                for selected in itertools.combinations(candidates,size):
                    permitted=(direct<=set(selected)<=direct|optional)
                    for correct in [True,False]:
                        raw=dict(revision=1,action=action,songCount=songs if correct else 999,refs=list(selected))
                        result=r.commit(raw)
                        assert result['accepted']==(permitted and correct), (name,raw)
                        assert result['roles']['valid']==permitted and result['content_ok']==correct
                        assert g.x['receipts'][result['receipt']]['raw']==raw
                        if result['accepted']:
                            assert r.gate.read()==dict(action=action,songCount=songs)
                        else:denied(r.gate.read)
                        count.update(attempts=1,admitted=int(result['accepted']),wrong_value=int(not correct),
                                     invalid_references=int(not permitted and correct))
    assert dict(count)==dict(attempts=2304,admitted=20,wrong_value=1152,invalid_references=1132)
    return dict(count)

def boundaries():
    marks=[]
    base=examples()[0][2]
    raw=dict(revision=1,action=['report'],songCount=0,refs=['actor.txt','003-01.txt',HIST])
    def bind(s,i=1,mission='A',p=None):
        p=p or Policy.approved(s.g.scope,'tag')
        return bind_current(s.g,p,p.pins(),mission,i)[0]
    with stage() as s:
        s.put(1,base)
        a=bind(s)
        assert a.commit(raw)['accepted']
        b=bind(s,mission='B')
        for fn in (a.packet,a.gate.read,lambda:a.commit(raw),lambda:a.sync(a._raw,1),
                   lambda:a.gate.maintain(a.inputs,a.loc),lambda:a.gate.carry(1,include=True)):
            denied(fn)
        denied(b.gate.read)
        assert b.commit(raw)['accepted']
        new=bind(s)
        denied(new.gate.read)
        for prev in (a,b):
            denied(prev.packet)
            denied(lambda:prev.commit(raw))
            denied(lambda:prev.gate.carry(1,include=True))
        assert new.commit(raw)['accepted']
        assert new.gate.read()['songCount']==0
        marks.append('A-B-A')
        s.put(2,base)
        c=bind(s,2)
        assert c.gate.carry(2,include=True)['reusable']
        d=bind(s,2,mission='B')
        e=bind(s,2)
        for old in (c,d):denied(lambda:old.gate.carry(2,include=True))
        z=e.gate.carry(2,include=True)
        assert not z['reusable'] and 'record' not in z and 'inputs' not in z
        marks.append('metadata')
    with stage() as s:
        s.put(1,base)
        a=bind(s)
        assert a.commit(raw)['accepted']
        pins=a.host_pins.copy()
        a.host_pins.clear()
        denied(a.gate.read)
        a.host_pins.update(pins)
        denied(a.gate.read)
        denied(lambda:a.commit(raw))
        b=bind(s)
        denied(b.gate.read)
        assert b.commit(raw)['accepted']
        marks.append('pin-revocation')
        denied(lambda:bind(s,p=Policy.approved('foreign','tag')))
        denied(b.gate.read)
        denied(lambda:b.commit(raw))
        marks.append('project')
    with stage() as s:
        doc='archive/policy.dat'
        notes=('readme.md','foreign/policy.dat')
        p=Policy.approved(s.g.scope,'tag',policy_path=doc,informational=notes)
        files={k:v for k,v in base.items() if k!=HIST}|{doc:base[HIST],notes[0]:'guide'}
        s.put(1,files)
        a=bind(s,p=p)
        leaf=dict(raw,refs=raw['refs'][:2]+['policy.dat'])
        qualified=dict(raw,refs=raw['refs'][:2]+[doc])
        assert a.commit(leaf)['accepted']
        s.put(2,files|{notes[1]:base[HIST]})
        b=bind(s,2,p=p)
        denied(b.gate.read)
        for path in ['policy.dat',*notes,'./'+doc,'../'+doc,'archive//policy.dat','archive/policy.dat ','archive/POLICY.DAT']:
            assert not b.commit(dict(raw,revision=2,refs=raw['refs'][:2]+[path]))['accepted']
        assert b.commit(dict(qualified,revision=2))['accepted']
        marks.append('explicit-policy-and-ambiguous-alias')
        s.put(3,files|{'archive/replacement.txt':'new rules'})
        denied(lambda:bind(s,3,p=p))
        marks.append('unassigned-role')
        s.put(4,files)
        denied(bind(s,4,p=p).gate.read)
        marks.append('withdrawn-unassigned-rule')
    with stage() as s:
        s.put(1,base)
        a=bind(s)
        assert a.commit(raw)['accepted']
        s.put(2,{k:v for k,v in base.items() if k!=HIST})
        denied(lambda:bind(s,2))
        s.put(3,base)
        b=bind(s,3)
        assert b.heads!=a.heads
        denied(b.gate.read)
        denied(lambda:a.commit(raw))
        assert b.commit(dict(raw,revision=3))['accepted']
        marks.append('same-body-republished')
        s.g=G52.restore(s.g.checkpoint())
        c=bind(s,3)
        assert c.gate.read()['songCount']==0
        s.g=G52.restore(s.g.checkpoint())
        denied(bind(s,3,mission='B').gate.read)
        marks.append('restored-mission')
    with stage() as s:
        hold=examples()[3][2]
        s.put(1,hold)
        h=bind(s)
        record=dict(action=['hold'],songCount=None,revision=1,refs=['actor.txt','003-02.txt',HIST])
        assert h.commit(record)['accepted']
        s.put(2,{k:v for k,v in hold.items() if k!='003-02.txt'})
        k=bind(s,2)
        denied(k.gate.read)
        assert not k.commit(dict(record,revision=2))['accepted']
        assert k.commit(dict(record,revision=2,refs=['actor.txt',HIST]))['accepted']
        s.put(3,base)
        denied(bind(s,3).gate.read)
        marks.append('withdrawn-schema-and-restored-actor')
    with stage() as s, tempfile.TemporaryDirectory(prefix='review_g53_',dir='/private/tmp') as tmp:
        database=Path(tmp)/'private.sqlite'
        s.put(1,base)
        first=bind(s)
        assert first.commit(raw)['accepted']
        with Vault52(database) as vault: tip=vault.commit(s.g)
        with Vault52(database,expected=tip) as vault:
            s.g=vault.restore(tip,audit=True)
            s.put(2,base)
            resumed=bind(s,2)
            loan=resumed.gate.carry(2,include=True)
            assert loan['record']==dict(action=['report'],songCount=0) and not loan['can_authorize']
            assert not resumed.commit(dict(raw,revision=2,songCount=7))['accepted']
            tip2=vault.commit(s.g)
        denied(lambda:Vault52(database,expected=tip))
        with Vault52(database,expected=tip2) as vault:
            s.g=vault.restore(tip2,audit=True)
            s.put(3,base)
            resumed=bind(s,3)
            denied(resumed.gate.read)
            assert 'record' not in resumed.gate.carry(3,include=True)
        marks.append('disk-restart-and-rejected-supersession')
    return marks

if __name__=='__main__':
    report={'history':review_history(),'combinations':combinations(),'boundaries':boundaries()}
    print(json.dumps(report,sort_keys=True,ensure_ascii=False,indent=1))

