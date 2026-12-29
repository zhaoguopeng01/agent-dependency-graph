"""Development-only recurrence checks on known P1b counterexamples. Never included in P1c scores."""
from runner import *
D=P/'development'
labels=[('T6',2),('N2',1),('K8',2)]
def subset_old():
    # Preserve original P1b tasks exactly, including the period numbering and no added archive.
    allcases=g.read(m.HERE/'data/inputs.json')
    return [(k,i,next(c for c in allcases if c['pair']==k)) for k,i in labels]
def run_old(live):
    assert g.read(D/'lock.json')['pins']==pins()
    if live:g.install()
    def once(job):
        key,idx,c=job
        old=record(D/key/'G3'/'0','G3',c['base'],None,live)['state']
        record(D/key/'G3'/str(idx),'G3',c['branches'][idx-1],old,live)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3 if live else 1)as pool:
        list(pool.map(once,subset_old()))
def pins():
    return {f:sha(P/f)for f in ['regression.py','g3.py','runner.py']}|dict(data=sha(m.HERE/'data/inputs.json'),old=sha(m.HERE/'lock.json'),model=g.identity())
def precheck():
    def fn(_,prompt,schema):
        return dict(items=[dict(key='1',policy=['A'],evidence=[['B']],context=[])],read=[])
    docs=[dict(id=k,file=k,role=r,text=t) for k,r,t in [('A','工作指示','旧办法'),('B','一手材料','签单')]]
    task=dict(scope='内部',goal='本次按新要求',docs=docs)
    st=network(task,None,fn)
    assert st['packet']['docs']==docs and st['packet']['goal']==task['goal']
    assert not st['reread'] and blank(st)['packet']['note']==''
    new=dict(task,docs=[dict(id='C',file='A',role='工作指示',text='新办法')])
    row=network(new,st,fn)
    assert row['events'][-1]['replaced']==['A'] and row['events'][-1]['touched']==['1']
    assert not set(row['packet']['docs'][i]['id']for i in range(2))-{'A','B'}
    assert 'A' in row['packet']['note'] and '旧办法' not in row['packet']['note']
    def missing(_,prompt,schema):return dict(read=[],items=[dict(key='1',policy=['Z'],evidence=[],context=[])])
    fallback=network(new,st,missing)
    assert fallback['fallback'] and len(fallback['packet']['docs'])==3
    assert len(st['events'])==1 and len(st['archive'])==2
    assert old_experiment.fingerprint()==g.read(m.HERE/'lock.json')['settings']
    g.put(P/'precheck.json',dict(checks=['fresh','version','source role','current task','invalid id fallback','independent fork','original pins'],backend=g.identity()))
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='check':
        precheck()
        g.put(D/'lock.json',dict(utc=g.utc(),pins=pins(),rationale='T6.2 再授权、N2.1 样例与转述、K8.2 统一时区。开发反例只试新方案，不重复对照，不估计改进率。'))
    else:
        assert mode in ('live','replay')
        run_old(mode=='live')
