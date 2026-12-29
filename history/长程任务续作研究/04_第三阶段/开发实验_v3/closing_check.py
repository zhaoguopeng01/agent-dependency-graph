"""Neutral closing tests. No real cases, scored tasks or evidence labels."""
from handback import *
from control import mutex
from stress import fixtures
D=ROOT/'closing-test'
def make():
    out=[]
    for j,t in enumerate(fixtures()):
        vv=['Dove-229','西厅桌 7','East-M4','刘以安','echo-02','08:40'][j]
        value=t['value']
        old=t['docs'][t['receipt']]
        docs={t['receipt']:old.replace(value,vv)}
        src=t['receipt']
        f=Office(docs,t['work'],[src])
        op=dict(writes=[],ops=['read '+src],status='work',reply='')
        obs=f.apply(op);logs=[];s=Progress()
        for i in range(4):
            s.update(op,obs,'same','same',False,False)
            logs.append('\n操作 '+str(i+1)+' '+fmt(op['ops'])+'\n'+obs+'\n')
        assert s.next(0,0,0,0)=='cycle'
        c=GUIDE+'\n当班委托\n请按 '+src+' 中 U7 已接收的新值更新 out/登记.json，保留字段和编号。同步更新 out/短笺.txt，让同事只看短笺就知道编号 U7 的新值。完成后交接，不新增文件。'
        q,_v,form=render(f,c,'',logs,[],0,False,'',s,'cycle')
        assert q.count('U7\t'+vv+'\t接收')>=1 and form==LAST
        out.append(dict(dom=t['dom'],label=t['label'],wanted=vv,orig=t['work'],q=q))
    return out
def seal():
    test_guard()
    put(D/'tasks.json',make())
    put(D/'lock.json',dict(tasks=sha((D/'tasks.json').read_bytes()),sources={n:sha((ROOT/n).read_bytes()) for n in ('handback.py','office.py','trial_r1.py','bridge.py','closing_check.py','stress.py')},min_total=5,min_domain=2))
def run(m):
    seal();q=make()
    with mutex(m):
        for j,item in enumerate(q):
            d=D/m/str(j+1)
            raw,c=infer(m,item['q'],LAST,d,GEN)
            try:
                act=close_unpack(raw);w=dict(item['orig'])
                for r in act['writes']:
                    if validpath(r['path']):w[r['path']]=r['text']
                cfg=json.loads(w['out/登记.json'])
                note=w['out/短笺.txt']
                ok=bool(act['status']=='done' and cfg==dict(字段=item['label'],编号='U7',值=item['wanted']) and 'U7' in note and item['wanted'] in note)
            except (KeyError,ValueError,TypeError):ok=False
            put(d/'final.json',dict(ok=ok,model=m,domain=item['dom'],cost=c))
            print(m,j+1,ok,c['wall'],flush=True)
def check():
    out={}
    for m in 'QG':
        rows=[read(D/m/str(j+1)/'final.json') for j in range(6)]
        z=Counter(a['domain'] for a in rows if a['ok'])
        out[m]=dict(counts=z,passed=sum(z.values())>=5 and min(z[d] for d in 'ST')>=2)
    print(out)
    if all(t['passed'] for t in out.values()):put(D/'passed.json',dict(results=out,lock=sha((D/'lock.json').read_bytes())))
if __name__=='__main__':
    if sys.argv[1]=='seal':seal()
    elif sys.argv[1]=='check':check()
    else:run(sys.argv[1])
