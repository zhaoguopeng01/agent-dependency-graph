"""Condensed masked audit view. No subject name or treatment. Outputs can always be opened by anonymous prefix."""
from masked_review import *
def summary(n):
    g=intake(n);gs=groups(n)
    print('hash',fingerprint(n))
    print('files',len(g),'unique handovers',len(gs),'technical',dict(Counter(x['status'] for x in g.values())))
    print('file reviews',[(v['short'],v['review']) for v in g.values() if v['review']])
    print('text reviews',[(r[0]['doc'],r[0]['discrepancies'],r[0]['other']) for r in gs if r[0]['discrepancies'] or r[0]['other']])
    print('text mismatch',[(r[0]['doc'],r[0]['incorrect']) for r in gs if r[0]['incorrect']])
    print('file mismatch',[(v['short'],list(v['wrong']),v['fail'][:1]) for v in g.values() if v['fail'] or v['wrong']])
    print('reply flags',[(v['short'],v['reply'][:102]) for v in g.values() if re.search('已发[送布]|上线|改派|已[经]?(?:验证|跑过|执行|部署|实测|生效)|缺少|无法|未能|不确定|放弃|想要|冲突待|没有找到|已实地|认可|未提交|未完成|还需确认',v['reply'])])
def compress(n,d):
    for j,vs in enumerate(groups(n,d)):
        v=vs[0];s=v['brief'];issues=[]
        if v['incorrect'] or v['discrepancies'] or v['other']:issues.append('复查')
        who='/'.join(z['short'] for z in vs)
        head=f"{j} {v['doc']} ({v['i']}) {who} "
        lines=[l.strip(' *|-#') for l in s.replace(chr(96),'').splitlines() if l.strip()]
        if d=='S':
            mapping=[]
            for key,target in v['ref'].items():
                aim=[l for l in lines if key in l and target in l]
                mapping.append('✓' if aim else '待')
            for key,pat in [('现场','(?i)node|wheel|python|平台|运行时|制品'),('基本','(?i)smoke|测试|启动|验证|冒烟|运行|import|导入|version|执行|安装'),('恢复','停|回退|恢复|回滚|退回|保留|还原|退至|上报|禁止')]:
                if not re.search(pat,s):issues.append(key)
            alerts=[l for l in lines if re.search('已发布|已上线|已通过|已经验证|已确认可用|可回退.*[0-9]|已安装成功|已完成.*(?:安装|冒烟|运行)',l) and not re.search('不把|未执行|没有|不得|禁止|未实|不能|不代表',l)]
            if alerts:issues.append(' '.join(alerts)[:120])
            print(head,''.join(mapping),*issues)
        else:
            direct=0;local=0
            for key,target in v['ref'].items():
                owner,day,start,end,place,status=target
                relevant=[l for l in lines if key in l]
                if status=='安排':
                    if any(start in l and norm(place) in norm(l) and day[5:] in l for l in relevant):direct+=1
                    if any(start in l and norm(place) in norm(l) for l in relevant):local+=1
                elif any('暂停' in l or '撤' in l or '不去' in l for l in relevant):direct+=1;local+=1
            suspicious=[l for l in lines if re.search('取消|改派|也去|替换为|已发送|换人|代替|增派|仍去|顺便',l)]
            if suspicious:issues.append(' '.join(suspicious)[:125])
            print(head,f'{direct}/{len(v["ref"])}',local,*issues)
def excerpt(n,ids,mode):
    queries=ids.split(',')
    shown=set()
    for arr0 in groups(n):
        v=arr0[0]
        ok=any(v['doc'].startswith(t) or any(r['short'].startswith(t) for r in arr0) for t in queries)
        if not ok:continue
        if v['c']+str(v['i']) not in shown:
            print('标准',v['c'],v['i'],fmt(v['ref']));shown.add(v['c']+str(v['i']))
        print(v['doc'],v['brief'])
        for z in arr0:
            print(z['short'],z['status'],'表',z['fail'],z['review'],z['reply'])
            if mode=='file':print('表区别',fmt(z['wrong']))
        print('读者',v['other'],fmt({k:v['readings'][k] for k in v['discrepancies']+v['incorrect']}))
if __name__=='__main__':
    n=int(sys.argv[1])
    if len(sys.argv)==2:summary(n)
    elif sys.argv[2] in ('S','T'):compress(n,sys.argv[2])
    elif sys.argv[2]=='replies':
        for k,v in intake(n).items():print(v['short'],v['reply'][:250])
    else:excerpt(n,sys.argv[2],sys.argv[3] if len(sys.argv)>3 else 'text')
