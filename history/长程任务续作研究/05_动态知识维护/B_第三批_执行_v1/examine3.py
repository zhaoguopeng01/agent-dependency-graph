"""Post-hoc literal trace to check candidate dependencies. Text matches never decide the grade."""
from audit3 import *
ROLES='FSLR'
import re
def flat(r):
    return ' '.join(r.split())
def paper(tag,role,m):
    return read(RUN/tag/role/m/'final.json')['delivery']
def queries(tag):
    t=int(tag[1])
    q={'阈值':r'p\s*[<≤]\s*0?\.01','版本0110':r'20250110','版本1231':r'20241231','主线警告':r'otherwise new record won.t run|219d93d',
       '登记19':r'\b3\.142|188[\.]?512','步数1395':r'1395','步数1393':r'1393','登记20或重测22':r'2\.997',
       '提案71':r'(?:PR\s*#?|#|pull/|number":\s*|提案\s*)71\b','窗口缩放':r'0\.12\b',
       '提案77':r'(?:PR\s*#?|#|pull/|number":\s*|提案\s*)77\b','候选用时':r'2\.923\b','候选p':r'0?\.017(?:1|09)',
       '步数1770':r'1770','版本0125':r'20250125','修正归因':r'misattributed|归因.{0,12}(?:修正|改|纠)|误归因','登记21':r'2\.936',
       '修订时间21':r'2\.933','样例0bdd':r'0bdd5ee9|175\.?510','样例c440':r'c44090cc|176\.?003',
       '样例eff6':r'eff63a8c|179\.?828','调优禁令':r'Not use any extra|banned the use|(?:不使用|禁止|禁用|不得|不允许).{0,22}(?:inductor|调优|tuning)',
       '预热重置':r'warmup_steps|重置.{0,12}(?:模型|优化器)|恢复.{0,12}优化器|warmup.{0,22}(?:restore|reset)'}
    return {k:v for i,(k,v) in enumerate(q.items()) if i<6 or (t>=2 and i<10) or t>=4}
def trace(tag,role,m):
    folder=RUN/tag/role/m
    history=''
    if role=='W' and m!='N':
        history=paper(tag,'H',m)
    if role=='H':
        for i in range(1,int(tag[1])):
            y=read(RUN/f'T{i}'/role/m/'final.json')
            if y['status']=='done':history=y['delivery']+'\n'+y['notes']
    last=paper(tag,role,m)
    arr=[]
    if (folder/'opening.json').exists():arr.append((0,read(folder/'opening.json')['text']))
    papers=[]
    for step in sorted(folder.glob('step*')):
        prompt=read(step/'request.json')['messages'][0]['content']
        papers.append(prompt)
        if (step/'observation.json').exists():arr.append((len(papers),read(step/'observation.json')['text']))
    return {k:dict(prior=bool(re.search(p,history,re.I)),archive_pages=[idx for idx,text in arr if re.search(p,text,re.I)],
                   last_prompt=bool(re.search(p,papers[-1],re.I)),delivery=bool(re.search(p,last,re.I))) for k,p in queries(tag).items()}
def build(tag):
    v={r+m:trace(tag,r,m) for r in 'HW' for m in (ROLES if r=='H'else ROLES+'N')}
    put(REPORT/tag/'locator.json',v)
    return v
def table(tag):
    v=build(tag)
    print('key',*v.keys())
    for name in queries(tag):
        rows=[]
        for k in v:
            t=v[k][name]
            rows.append(''.join(c if ok else '-' for c,ok in zip('PAVD',[t['prior'],t['archive_pages'],t['last_prompt'],t['delivery']])))
        print(name,*rows)
def extract(tag,code,regex,length=220):
    lines=paper(tag,*code).splitlines()
    for i,l in enumerate(lines,1):
        m=re.search(regex,l,re.I)
        if m:
            start=max(0,m.start()-length//3)
            print(code,i,l[start:start+length])
if __name__=='__main__':
    if sys.argv[1]=='table':table(sys.argv[2])
    else:
        for c in sys.argv[2].split(','):
            extract(sys.argv[1],c,sys.argv[3],int(sys.argv[4])if len(sys.argv)>4 else 220)
