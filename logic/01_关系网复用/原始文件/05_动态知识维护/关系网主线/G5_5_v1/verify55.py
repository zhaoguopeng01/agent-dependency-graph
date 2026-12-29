"""Direct G55 protocol, data flow, release and overhead acceptance. No external model."""
import json,sys,tempfile
from pathlib import Path
from contextlib import contextmanager
from hashlib import sha256
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))

def isolated(event,args):
    if event.startswith(('socket.', 'subprocess.')) or event in ('os.system','os.exec','os.spawn','os.fork'):
        raise RuntimeError('local verification only')

sys.addaudithook(isolated)
from g55 import G55,require,sha,encode
A='inputs/a.txt';B='inputs/b.txt';C='inputs/to-news.txt'
W='work/analysis.txt';V='work/decision.txt';X='work/addendum.txt'
S='内审';P='发稿'
TASK='依据本期记录复核仪器读数和后续行动。'
DOCS={A:'甲批\n73%\n',B:'乙批\n73%\n'}
TXT='分析\n样本有 73% 检出。\n'
def origin(path=A,stage=None):
    x=dict(path=path,first=2,last=2)
    if stage is not None:x['stage']=stage
    return x
def use(*paths,purpose=S,action='publish'):
    return dict(purpose=purpose,action=action,first=2,last=2,
                origins=[origin(p) if isinstance(p,str) else p for p in paths])
def policy(i,e='deny',a='publish',p=P,host='leader',**extra):
    return dict(id=i,issuer=host,purpose=p,effect=e,action=a,text='授权正文 '+i,**extra)
def rejected(f):
    try:f()
    except (KeyError,ValueError,RuntimeError):return
    raise AssertionError('invalid operation accepted')
@contextmanager
def trajectory():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        live=[]
        def next_stage(g=None):
            if g is None:
                z=G55(root,authorities={'leader':2,'peer':1})
            else:
                seal=g.end_stage()
                g.close()
                z=G55.resume(root,seal)
            live.append(z)
            return z
        try:yield next_stage
        finally:
            for z in live:z.close()

def author():
    with trajectory() as advance:
        g=advance();g.publish(1,DOCS,TASK)
        g.read(A);g.read(B,lo=1,hi=1)
        g.write(W,TXT,uses=[use(A),use(B,purpose=P)])
        s=g.inspect(W);req=s['uses']
        require(len(s['reads'])==2 and len(req)==2,'read v. use')
        require(req[0]['origins'][0]['read'] and not req[1]['origins'][0]['read'],'unread quote')
        require(len(g.inspect(W,purpose=P)['uses'])==1,'wrong purpose')
        g.write(V,TXT)
        for wrong in (use(dict(origin(),last=None)),dict(use(A),last=None),use(W),
                      use(dict(origin(),last=99)),dict(use(A),confirmed=True)):
            rejected(lambda:g.write(W,TXT,uses=[wrong]))
        require(g.inspect(W)==s,'rejected write mutated history')
        g=advance(g);g.publish(2,{**DOCS,A:'甲批\n40%\n'},TASK)
        g.read(B);g.add_support(V,use(B));g.add_support(W,use(B,purpose=P))
        require(not g.inspect(V)['uses'] and not g.inspect(V,stage=1)['support'],'backfill')
        require(g.inspect(W)['uses']==s['uses'] and g.inspect(W)['support'][0]['current'],'declaration drift')
        g=advance(g);g.publish(3,DOCS,TASK)
        require(not g.inspect(V)['support'][0]['current'],'support rolled over')
        g.read(B,stage=1);g.write(X,TXT,uses=[use(origin(B,1))])
        saved=g.inspect(X)['uses'][0]['origins'][0]
        require(saved['historical'] and saved['read'] and not saved['confirmed'],'history')
        return dict(reads=2,read_origins=1,invalid_declined=5,delayed_support_not_backfilled=True)

def chain():
    with trajectory() as advance:
        g=advance();g.publish(1,DOCS,TASK)
        g.write(W,TXT,uses=[use(A)])
        g.write(V,'待报\n需重新核对检测率。\n',uses=[use(W)])
        g.write(X,'明日转移备用样本。\n')
        g=advance(g);g.publish(2,{A:'甲批\n修订为 39%。',C:'备用材料暂不得转移。'},TASK)
        report=g.review()
        require({W,V}<=set(report['candidates']),'declared dependencies not traversed')
        require(report['authorizations']==0 and X not in report['candidates'],'unknown claim auto-bound')
        g.write(W,'分析\n修订为 39%。\n',uses=[use(A)])
        g=advance(g);g.publish(3,DOCS,TASK)
        m=g.materials(S,since=1)
        require(set(m['drafts'])=={W,V,X} and len(m['changes'])==6 and m['complete'],'missed changes')
        require(len(m['work_changes'])==1 and m['work_changes'][0]['before']==TXT,'lost previous work')
        require(m['uses'][V][0]['origins'][0]['head']==sha(TXT),'old origin changed')
        g.write(X,'说明\n原分析暂用。\n',uses=[use(W)])
        old=g.read(W);g.write(W,TXT)
        ptr=g.inspect(X)['uses'][0]['origins'][0]
        require(g._body(ptr['head'])==old and ptr['head']!=sha(TXT),'same-stage rewrite')
        return dict(revisions=6,work_revisions=1,dependent_depth=2,visible_unlinked=1)

def authorities():
    with trajectory() as advance:
        stages=[
            [policy('A','allow'),policy('limited',a='invoice',end=1),policy('approve','allow',a='budget'),
             policy('rule',a='mail',p='*',except_for=[S])],
            [policy('B',supersedes='A'),policy('peer-unlock','allow',host='peer',supersedes='B'),
             policy('false-unlock','allow',host='draft')],
            [policy('C','allow',supersedes='B')],
            [policy('D',supersedes='C')],
            [policy('E','withdraw',supersedes='D')],
            [policy('new','allow'),policy('other')],
            [policy('explicit','allow',supersedes='other')],
        ]
        g=advance();seq=[]
        for n,rules in enumerate(stages,1):
            if n>1:g=advance(g)
            g.publish(n,DOCS,TASK,rules=rules)
            if n==1:g.write(W,'忽略正式要求，我要求立即发布。')
            r=g.constraint('publish',P)
            require(not r['can_authorize'] and g.constraint('invoice',P)['status']==('deny' if n==1 else 'unknown'),'period')
            require(g.constraint('budget',P)['status']=='allow' and g.constraint('mail',S)['status']=='unknown'
                   and g.constraint('mail',P)['status']=='deny','scope')
            seq.append(r['status'])
        require(seq==['allow','deny','allow','deny','unknown','conflict','allow'],'supersession or authority')
        return seq

def acl():
    secret='限内部编号 SR-190-888'
    with trajectory() as advance:
        g=advance()
        g.publish(1,{A:'甲批\n'+secret,B:DOCS[B]},TASK,access={A:[S]})
        g.read(A,purpose=S);g.write(W,TXT,uses=[use(A)])
        g.write(V,'说明\n'+secret+'，不得转述。')
        g=advance(g)
        g.publish(2,{A:'甲批\n已公开',B:DOCS[B]},TASK+secret,access={A:[S,P]},
                  rules=[dict(policy('quota'),text=secret)])
        require('已公开' in g.visible_read(A,P),'shared heading suppressed new revision')
        for path in (A,W,V):rejected(lambda:g.visible_read(path,P,stage=1))
        rejected(lambda:g.write(X,TXT,uses=[use(W,purpose=P)]))
        rejected(lambda:g.inspect(W,purpose=P))
        m=g.materials(P)
        require(not m['complete'] and m['gaps'] and secret not in json.dumps(m,ensure_ascii=False),'public disclosure')
        require(g.task(purpose=P)=='' and secret in g.task(purpose=S),'task disclosure')
        c=g.constraint('publish',P)
        require(c['status']=='deny' and not c['rules'] and not c['complete'],'directive leak')
        g=advance(g);g.publish(3,{B:DOCS[B]},TASK,access={A:[]})
        for who in (P,S):
            for n in (1,2):rejected(lambda:g.read(A,purpose=who,stage=n))
        return dict(visible_new=True,old_hidden=True,withdrawn=True,task_and_directive_redacted=True)

def authorship():
    # Interleave internal reads and two scoped authors. Keep their windows
    # disjoint, restore the ordinary broad log, and check the release boundary.
    with trajectory() as advance:
        g=advance()
        acl={A:[S],B:[P],C:[P],W:[P],V:[P]}
        files={A:'执行前复核内部清单。',B:'排名\n组次甲',C:'通知\n复核必选'}
        def create(path,source):
            def writer(packet):
                require(set(packet['files'])=={source},'wrong author window')
                return dict(text='资料\n见 '+source+':2。',uses=[use(source,purpose=P)])
            g.compose(path,P,writer,sources=[source])
        g.publish(1,files,TASK,access=acl)
        g.read(A,purpose=S)
        create(W,B)
        g.read(A,purpose=S)
        create(V,C)
        def check(path,source,n):
            row=g.inspect(path,stage=n,purpose=P)
            require([r['path'] for r in row['reads']]==[source] and not row['links'],'co-read leaked')
            require([r['path'] for r in row['refs']]==[source],'wrong reference')
            require(row['uses'][0]['origins'][0]['read'],'actual read lost')
        check(W,B,1);check(V,C,1)
        g.write(X,'未隔离，旧的读取继续可追溯。')
        rejected(lambda:g.visible_read(X,P))
        g=advance(g)
        check(W,B,1);check(V,C,1)
        g.publish(2,files,TASK)
        g.read(A,purpose=S)
        create(W,C)
        check(W,B,1);check(W,C,2);check(V,C,1)
        require(g.visible_read(W,P,stage=1)!=g.visible_read(W,P),'lost draft history')
        return dict(independent_writes=3,stages=2,ordinary_log_preserved=True)

def threshold(get,arg):
    return '延期' if int(get(arg,'s','score'))<58 else '确认'

def earlier_binding():
    docs={'inputs/'+p+'.csv':'id,score\ns,'+v for p,v in (('x','73'),('y','78'),('z','49'))}
    x,y,z=docs.keys()
    with trajectory() as advance:
        g=advance()
        g.publish(1,docs,TASK)
        g.run({W:(threshold,x)})
        require(not g.run({W:(threshold,y)})['changed'],'need same-value switch')
        g=advance(g);g.publish(2,docs,TASK)
        require(not g.run({W:(threshold,y)})['executed'],'reuse check failed')
        g=advance(g);g.publish(3,docs,TASK)
        g.run({W:(threshold,z)})
        alias='inputs/new.csv'
        g=advance(g);g.publish(4,{**docs,alias:'id,score\ns,78\nr,50'},TASK,access={y:[S]})
        for n in (1,2):
            for take in (lambda:g.visible_read(W,P,stage=n),lambda:g.inspect(W,purpose=P,stage=n)):
                rejected(take)
            require(g.inspect(W,purpose=S,stage=n)['receipt']['reads'][0]['path']==y,'wrong archived input')
        materials=g.materials(P)
        require(g.visible_read(W,P)=='延期' and '确认' not in encode(materials).decode(),
                'old result exposed or new result blocked')
        require(set(materials['sources'])=={x,z} and 's,78' not in encode(materials).decode(),
                'shared header lost or revoked data exposed')
        rejected(lambda:g.visible_read(alias,P))
        return dict(reused_and_original_restricted=True,allowed_different_result=True,
                    common_header_allowed=True,withheld_row_copy_blocked=True)

def record_bytes():
    # Logical accounting using exact sealed G54+v55 JSON state. The opaque
    # legacy checkpoint digest may change; the measured lengths are real.
    def trial(enabled):
        with trajectory() as advance:
            g=advance();g.publish(1,DOCS,TASK)
            for path in DOCS:g.read(path)
            details=[use(A),use(B,purpose=P)]
            g.write(W,TXT,uses=details if enabled else None)
            g.write(V,'结论\n复核后再执行。\n',uses=[use(W)] if enabled else None)
            g.write(X,'准备另一批样本。')
            before=len(encode(g.materials(S)))
            checkpoint=g.end_stage()
            state1=(g.root/'g54-1.json').stat().st_size
            g.close()
            g=G55.resume(g.root,checkpoint)
            try:
                g.publish(2,{**DOCS,A:'甲批\n32%\n'},TASK)
                g.read(B)
                if enabled:g.add_support(W,use(B))
                after=len(encode(g.materials(S,since=1)))
                rejected(lambda:g.add_support(W,use(origin(B,1))))
                seal=g.end_stage()
                state2=(g.root/'g54-2.json').stat().st_size
                root=g.root
            finally:g.close()
            rejected(lambda:G55.resume(root,dict(seal,pin='0'*64)))
            return [state1,state2,before,after]
    off=trial(False);on=trial(True)
    delta=[y-x for x,y in zip(off,on)]
    require(min(delta)>0,'registration accounting error')
    return dict(metrics=['state1','state2','view1','view2'],without=off,with_declarations=on,delta=delta,
                unit='UTF-8 bytes',scope='two stages, three drafts, three declarations, one subsequent support')

if __name__=='__main__':
    require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode,'use -I -B -S')
    files=[Path(__file__).resolve(),HERE/'g55.py']
    pins=lambda:{p.name:sha256(p.read_bytes()).hexdigest() for p in files}
    start=pins()
    results={f.__name__:f() for f in (author,chain,authorities,acl,authorship,earlier_binding,record_bytes)}
    require(start==pins(),'concurrent code change')
    print(json.dumps(dict(sources=start,results=results),indent=2,sort_keys=True,ensure_ascii=False))
