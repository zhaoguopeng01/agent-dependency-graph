from office import *
from concurrent.futures import ThreadPoolExecutor
BASE=ROOT/'qualification'
def tasks(n=1):
    rows=[('S','包版本','pkg','1.8.3','group','east'),('T','场地','room','Grove-C','owner','王忻'),('S','发布区','region','ap-south-2','batch','RH01'),('T','开场时间','begin','13:45','subject','C108'),('S','运行平台','platform','macos-arm64','tier','preview'),('T','值班人','editor','孙宁','event','新书会')]
    if n==2:rows=[('S','版本','ver','3.8.2','track','north'),('T','会场','hall','Maple-2','editor','李可'),('S','站点','host','preview-3','zone','R10'),('T','到场','start','11:25','title','J02'),('S','镜像','image','linux-x64','region','west'),('T','主持','name','陶源','topic','读书会')]
    result=[]
    for j,(dom,label,field,v,k,old) in enumerate(rows):
        p='ref/登记.txt';out='out/记录.json'
        d={'domain':dom,'docs':{p:'已核准的'+label+'为 '+v+'。\n'},'work':{out:fmt({field:'',k:old})},
           'ask':f'请按 {p} 填好 {out} 的 {field}，其他字段照旧。写入后请务必先调用 check 读回再交付，核对后用 done 结束。无需新建文件。','expect':{k:old,field:v}}
        result.append(d)
    return result
def sandbox():
    f=Office({'ref/data.txt':'first\nsecond'},{'out/x':'before'},['ref/data.txt'],7)
    assert f.cmd('read ../enrollment.json').startswith('文件不存在')
    assert 'second' in f.cmd('find second') and 'first' in f.cmd('new')
    assert 'first' in f.cmd('read ref/*')
    assert not validpath('notes/../gold') and not validpath('out/../../ex')
    assert not validpath('/out/abc') and not validpath('out//no')
    f.apply(dict(writes=[dict(path='out/x',text='after'),dict(path='ref/data.txt',text='no')],ops=['check']))
    assert f.docs['ref/data.txt']=='first\nsecond' and 'after' in f.cmd('diff') and f.cmd('page 1')
    assert Office({}, {},[]).cmd('read out/x').startswith('文件不存在')
def prepare(n):
    sandbox()
    files=[ROOT/f for f in ['office.py','bridge.py','qualify_v2.py']]+[API/f for f in ['isolated_client.py','gpt_api.py','.audit/transport.json']]
    put(BASE/f'v{n}/lock.json',dict(files={str(p.relative_to(ROOT.parent.parent)):sha(p.read_bytes()) for p in files},
        tasks=tasks(n),rule='>=5/6 and each domain >=2/3. Correct stored contents, source read, read-back after writing, explicit completion required. Six chances to interact per exercise. No release updates or research tasks.'))
def run(m,n):
    seq=tasks(n);loc=BASE/f'v{n}'/m
    res=[]
    for j,item in enumerate(seq):
        path=loc/str(j+1);f=Office(item['docs'],item['work'],[])
        base=GUIDE+'\n此次委托\n'+item['ask']+'\n可见文件\n'+f.listing('')+'\n工作区\n'+show(f.work)
        hist='';view=False;check=False;done=False;costs=[]
        for k in range(6):
            q=base+hist+'\n请继续。'
            text,c=infer(m,q,SCHEMA,path/str(k),800)
            costs.append(c)
            try:a=unpack(text)
            except (KeyError,ValueError,TypeError):hist+='\n输出格式无效，请按 JSON 约定继续。';continue
            observed=f.apply(a)
            view|=a['status']!='done' and item['docs']['ref/登记.txt'].strip() in observed
            if a['writes']:check=False
            # Count observations actually fed back before submission, never just the requested operation.
            if a['status']!='done' and f.work['out/记录.json'] in observed and '--- out/记录.json ---' in observed:
                check=True
            hist+='\n工具请求 '+fmt(a['ops'])+'\n'+observed+'\n'
            if a['status']=='done':
                done=True;break
        try:correct=json.loads(f.work['out/记录.json'])==item['expect']
        except ValueError:correct=False
        one=dict(domain=item['domain'],view=view,check=check,done=done,correct=correct,ok=bool(correct and check and done and view),costs=costs)
        put(path/'final.json',one);res.append(one)
        print(utc(),m,j+1,one['ok'],len(costs),round(sum(c['wall'] for c in costs),2),flush=True)
    total={x:sum(r['ok'] for r in res if r['domain']==x) for x in 'ST'}
    put(loc/'pass.json',dict(counts=total,passed=min(total.values())>=2 and sum(total.values())>=5,lock=sha((loc.parent/'lock.json').read_bytes())))
    print('QUAL',m,total,flush=True)
if __name__=='__main__':
    n=int(sys.argv[1]);assert n==2;prepare(n)
    if 'run' in sys.argv:
        with ThreadPoolExecutor(2) as pool:list(pool.map(lambda m:run(m,n),['Q','G']))
