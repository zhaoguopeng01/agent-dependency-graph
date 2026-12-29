"""Run a local, receipt-checked audit in frozen tranches. No service access unless explicitly called with run/first."""
from simple3 import *
from continue3 import B3,sealed,whole
from standards2 import B2,readcsv,save_csv,sha
from concurrent.futures import ThreadPoolExecutor,as_completed
import reader,importlib
MAIN=('C','B','Root','Pair','Sparse','O')
BASE=ROOT/'protocols'
def dfolder(trial):return B3/trial
def blind(trial):return ROOT/'audit'/('blind3'+trial)
def oldpaths():
    return {q['sha']:B2/'sol'/q['event']/q['arm']for q in g.read(BASE/'02.reader.lock.json')['spec']['jobs']if not q['same']}
def profile(trial):
    assert trial in ('a','b','c')
    return reader if trial!='c'else importlib.import_module('notice3')
def preps(trial):
    folder=dfolder(trial);module=profile(trial)
    if trial=='a':X=db()
    else:X=whole()
    task=g.read(folder/'tasks.json')
    routed={(r['decision'],r['method']):r for r in readcsv(folder/'routes.csv')}
    history=oldpaths()if trial=='a'else {}
    jobs=[];data={};first={};used=set()
    for key,meta in sorted(task.items(),key=lambda x:(x[1]['batch'],x[0])):
        n=meta['batch']
        if not n:continue
        for arm in meta.get('arms',MAIN):
            seq=meta['oracle']if arm=='O'else routed[key,arm]['prior'].split()
            assert len(set(seq))==len(seq)
            assert all(X[y]['project']==X[key]['project']and X[y]['ts']<X[key]['ts']for y in seq)
            pack=packet(X[key],[X[x]for x in seq]);npack=t.count(pack)
            assert npack<=PACK,(key,arm,npack)
            if arm!='O':assert npack==int(routed[key,arm]['tokens'])
            digest=module.fingerprint(pack)
            code=h(('shuffle/3'+trial+'/'+digest).encode())[:10].upper()
            if digest in history:
                where=history[digest];source='old'
                assert g.read(where/'observed.json')['req']==digest
                code=h(('obscure|'+digest).encode())[:9].upper()
            elif digest in first:
                where=first[digest];source='shared'
                assert data[digest]==pack
            else:
                where=folder/'sol'/key/arm;source='new';first[digest]=where
            assert digest in data or code not in used
            used.add(code);data[digest]=pack
            jobs.append(dict(phase=n,event=key,method=arm,sha=digest,packet=npack,prior=seq,code=code,receipt=str(where.relative_to(ROOT)),source=source))
    jobs.sort(key=lambda r:(r['phase'],h(('queue/'+r['sha']).encode()),r['source']!='new',r['method']))
    assert len(used)==len(data)
    return jobs,data
def validate(trial,start=False):
    sealed();module=profile(trial)
    folder=dfolder(trial)
    jobs,data=preps(trial)
    files=[BASE/'03.lock.json',BASE/'03_时段与岗位.md',ROOT/'dispatch3.py',Path(module.__file__),folder/'tasks.json',folder/'routes.csv',folder/'support.json']
    if trial=='a':files.extend([BASE/'02_行动验收.md',ROOT/'cheap3.py'])
    else:files.extend([BASE/('03'+trial+'_行动验收.md'),BASE/('03'+trial+'.evidence.json')])
    cfg=dict(files={str(x.relative_to(ROOT)):sha(x)for x in files},model=t.ident(),limits=[t.BUD,t.PACK,t.OUT],jobs=jobs)
    lock=BASE/('03'+trial+'.read.json')
    if start:record(lock,dict(utc=utc(),config=cfg))
    assert g.read(lock)['config']==cfg
    print(trial,'rows',len(jobs),'unique',len(data),'new',Counter(q['phase']for q in jobs if q['source']=='new'),'material',sum(q['packet']for q in jobs if q['source']=='new'),flush=True)
    return jobs,data
def read_one(trial,q,data,live):
    folder=ROOT/q['receipt']
    if live:
        assert q['source']=='new'
        print('begin',q['phase'],q['event'],q['method'],q['packet'],flush=True)
    result=profile(trial).reviewable(folder,data[q['sha']],live)
    assert result['req']==q['sha'] and result['packet']==q['packet']
    if live:print('end',q['event'],q['method'],result['total'],result['usage']['wall'],result['unknown'],result['no_result'],flush=True)
    return result
def audit(trial,jobs,data,n,write):
    real={};totals=Counter();ticks=Counter();threads=set()
    for stage in range(1,n+1):
        entries=[];issues=[]
        for q in jobs:
            if q['phase']!=stage:continue
            fingerprint=q['sha']
            if fingerprint not in real:
                w=read_one(trial,q,data,False);real[fingerprint]=w
                assert w['usage']['thread']not in threads
                threads.add(w['usage']['thread'])
                if q['source']=='new':ticks['actual']+=w['total'];ticks['real']+=1
                else:assert q['source']=='old'
                assert not w['over'] and w['usage']['input']>0 and w['usage']['output']>0 and w['usage']['stop']=='stop'
            w=real[fingerprint]
            totals[q['method']]+=w['total']
            if w['no_result']or w['unknown']:issues.append(q['code'])
            entries.append(dict(code=q['code'],method=q['method'],tokens=w['total'],obs=sha(ROOT/q['receipt']/'observed.json')))
        assert entries
        qa=dict(trial=trial,phase=stage,lock=sha(BASE/('03'+trial+'.read.json')),observations=entries,totals=dict(totals),spent=dict(ticks),flags=issues)
        path=dfolder(trial)/f'qa{stage}.json'
        if write and stage==n:record(path,qa)
        assert g.read(path)==qa
        print('PASS',trial,stage,dict(ticks),dict(totals),'flag',issues,flush=True)
    return real
def main(args):
    trial,action=args[:2];assert action in ('prepare','check','first','run')
    jobs,data=validate(trial,action=='prepare')
    if action=='prepare':return
    num=int(args[2]) if len(args)>2 else 1
    if action=='check':return audit(trial,jobs,data,num,True)
    if num>1:
        audit(trial,jobs,data,num-1,False)
        assert (BASE/f'03{trial}_检查{num-1}.md').exists()
    batch=[j for j in jobs if j['phase']==num and j['source']=='new']
    if batch:
        g.install()
        if action=='first':return read_one(trial,batch[0],data,True)
        with ThreadPoolExecutor(max_workers=2)as pool:
            it=iter(batch);active={}
            while True:
                while len(active)<2:
                    q=next(it,None)
                    if q is None:break
                    f=pool.submit(read_one,trial,q,data,True);active[f]=q
                if not active:break
                f=next(as_completed(active));del active[f]
                res=f.result()
                if res['over']:raise RuntimeError('usage anomaly')
    audit(trial,jobs,data,num,True)
if __name__=='__main__':main(sys.argv[1:])
