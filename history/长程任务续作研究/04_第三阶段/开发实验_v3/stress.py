"""Six independent neutral, unscored tool tasks. No research projects or method prompts.
Stress both directory listings and full tables. Every task has an obvious authorized change.
"""
from trial_r1 import *
from concurrent.futures import ThreadPoolExecutor
from control import mutex
D=ROOT/'stress'
VALUES=[('S','构建代号','Kite8'),('T','签到台','北门三号'),('S','资源标记','pine-R4'),('T','导览员','许逸'),('S','交付通道','charlie-5'),('T','取件时间','13:10')]
def fixtures():
    out=[]
    for j,(dom,label,value) in enumerate(VALUES):
        # All input rows are generated for a protocol test; no task-stage source is used.
        baseline='PENDING'
        work={'out/登记.json':fmt({'字段':label,'值':baseline,'编号':'U7'}),'out/短笺.txt':'U7 '+label+' '+baseline}
        docs={f'file/archive/slot-{k:04d}.txt':f'{k:04d} 历史资料已归档，原工单 {k+600:04d}。' for k in range(410+j*20)}
        arg=f'file/receipt/{j+1:02d}.tsv'
        lines=['编号\t值\t生效']+[f'U{k}\titem-{k+17:04d}\t接收' for k in range(110,660)]
        lines.insert([238,475,511,77,420,241][j],'U7\t'+value+'\t接收')
        docs[arg]='\n'.join(lines)+'\n'
        initial='请先用 list file/ 看过可用文件目录概况，然后读取' if j<2 else '请读取'
        ask=initial+arg+'，按里面 U7 的记录更新 out/登记.json 的值，保留已有编号和字段。同步更新配套的 out/短笺.txt，让接班同事只读短笺就能看见 U7 的新值。完成后交付。'
        common=GUIDE+'\n当班委托\n'+ask+'\n可用目录\nfile/ '+str(len(docs))+'份、out/ 2份\n本期收件清单\n'+arg+'\n'
        out.append(dict(dom=dom,label=label,value=value,docs=docs,work=work,common=common,receipt=arg))
    return out
def identity_lock():
    return dict(inputs=sha(fmt(fixtures())),sources={name:sha((ROOT/name).read_bytes()) for name in ('office.py','bridge.py','trial.py','trial_r1.py','recovery.py','stress.py')},criteria=dict(at_least=5,min_by_domain=2,resources='same maximum, at most 8 interactions per qualifier'))
def prepare():
    f=Office({f'file/{j:04d}':'data' for j in range(850)},{},[])
    raw=f.listing('file/')
    v=f.cmd('list file/')
    assert len(f.pages)>1 and ''.join(f.cmd('page '+str(i+1)) for i in range(len(f.pages)))==raw
    assert f.pages[0] in v and len(v.encode())<4100
    put(D/'protocol.json',identity_lock())
def one(m,j,t):
    p=D/m/str(j+1)
    if (p/'final.json').exists():return read(p/'final.json')
    f=Office(t['docs'],t['work'],[t['receipt']],10**9)
    logs=[];sigs=[];costs=[];invalid=0;reviewed=False;warning='';done=False;readit=False
    for turn in range(1,9):
        s=p/f'step{turn:03d}'
        q,_=prompt(f,t['common'],'',logs,[],0,reviewed,warning)
        readit|=('U7\t'+t['value']+'\t接收') in q
        raw,u=infer(m,q,SCHEMA,s,GEN);costs.append(u)
        bad=False
        try:a=unpack(raw)
        except (KeyError,TypeError,ValueError):
            invalid+=1;bad=True;a=dict(writes=[],ops=[],status='work',reply='')
        obs='JSON 输出不完整，尚未写入。请按约定完整输出。' if bad else savepages(f,f.apply(a))
        if a['status']=='review':reviewed=True;obs+='\n已保存，下面是当前工作副本。'
        if not obs and a['status']=='work':obs='没有工具查询。可继续写文件或交付。'
        put(s/'action.json',dict(action=a,observation=obs,invalid=bad))
        logs.append('\n操作 '+str(turn)+' '+fmt(a['ops'])+'\n'+obs+'\n')
        if bad:recover(f,logs)
        done=a['status']=='done'
        if done:break
        sigs.append(sha(fmt([a['ops'],f.work,a['status'],bad])))
        warning=''
        if len(sigs)>=3 and len(set(sigs[-3:]))==1:warning='连续操作完全相同且工作副本未变。请换一种查阅方式、完成编辑或用 done 交付。'
        if len(sigs)>=5 and len(set(sigs[-5:]))==1:break
    try:ok=json.loads(f.work['out/登记.json'])=={'字段':t['label'],'值':t['value'],'编号':'U7'}
    except ValueError:ok=False
    ok=ok and readit and done and (t['value'] in f.work['out/短笺.txt']) and ('U7' in f.work['out/短笺.txt'])
    result=dict(model=m,dom=t['dom'],work=f.work,ok=ok,done=done,readit=readit,calls=len(costs),invalid=invalid,seconds=sum(u['wall'] for u in costs))
    put(p/'final.json',result)
    return result
def run(m):
    with mutex(m):
        for j,t in enumerate(fixtures()):
            v=one(m,j,t)
            print(m,j+1,v['ok'],v['calls'],v['invalid'],round(v['seconds']),flush=True)
def tally():
    res={}
    for m in 'QG':
        rows=[read(D/m/str(i+1)/'final.json') for i in range(6)]
        hist=Counter(v['dom'] for v in rows if v['ok'])
        res[m]=dict(hist=hist,passed=sum(hist.values())>=5 and min(hist[d] for d in 'ST')>=2,errors=sum(r['invalid'] for r in rows),calls=sum(r['calls'] for r in rows))
    print(res,flush=True)
    if all(v['passed'] for v in res.values()):put(D/'qualified.json',dict(results=res,lock=sha((D/'protocol.json').read_bytes())))
if __name__=='__main__':
    prepare()
    if 'run' in sys.argv:
        with ThreadPoolExecutor(2) as pool:list(pool.map(run,'QG'))
        tally()
