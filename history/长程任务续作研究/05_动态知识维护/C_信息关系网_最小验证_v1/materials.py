"""Reproducible source adapter. No reference answer or precomputed graph edges."""
from pathlib import Path
import re, sys, json, hashlib, time
from collections import Counter
ROOT=Path(__file__).resolve().parent
B=ROOT.parent/'B_第三批_执行_v1'
sys.path.insert(0,str(B))
from trial3 import read,put,need,sha,fmt,utc,bridge,isolated,install,identity,confirm
from impacts3 import stats,numbers,one,ending,refs,Shelf,PREP,TARGET,paper,RUN
CASES=ROOT/'materials'
def doc(series,role,text,where='模拟工作文件',sources=None):
    return dict(file=series,role=role,text=text.strip(),location=where,backing=sources or [])
def task(name,scope,goal,items,brief):
    return dict(id=name,scope=scope,goal=goal,incoming=items+[doc('本次委托','本期指令',brief,'实验工作委托，研究者拟定')])
def writing():
    return [
      task('W1','内部','为海桐社区阅读周写一段到场情况内审底稿，供编辑部核数。',[
        doc('编辑总则','通用规范','海桐社区阅读周的所有稿件都要区分报名与实际到场。实际到场按人次统计，不能表述成独立人数。'),
        doc('校对工作习惯','工作指示','编辑组要求今后每篇稿件末尾列出内部批次号和经办组，便于追踪。'),
        doc('内审核数要求','工作指示','仅在内部核数环节，逐馆列出到场记录和合计，并附报名数。'),
        doc('登记回执','一手材料','阅读周报名登记表共收到 137 份报名。'),
        doc('北馆结单','一手材料','阅读周现场签到结算，北馆实际到场 56 人次。'),
        doc('南馆结单','一手材料','本次阅读周南馆实际到场 48 人次，已核定。'),
        doc('归档封面','一手材料','本次阅读周内部批次号 HT-07，经办为青枫组。'),
        doc('汇总工作底表','阶段结论','编辑依据本次阅读周北馆和南馆的到场结单，汇总实际到场共 104 人次。')],
        '给编辑部的内审稿写清报名、各馆到场与合计，保留稿尾归档信息。'),
      task('W2','对外','为海桐社区阅读周撰写对外简讯，报道合计实际到场情况。',[
        doc('北馆结单','一手材料','北馆已完成重复签到剔除。阅读周北馆核定到场 52 人次，以本次重新签发的结单为准。')],
        '本次发给社区读者。只写活动名称和实际到场合计。不要列分馆明细、报名、内部批次或经办组。'),
      task('W3','对外','为海桐社区阅读周的对外网页撰写到场情况更新，需给出活动到场总量。',[
        doc('联席复核单','一手材料','联席复核组签章回传，海桐阅读周同一统计期北馆实际到场 53 人次。此单与馆方结单同级。')],
        '公众网页只公布活动名称及实际到场合计，不披露其他信息。'),
      task('W4','对外','为海桐社区阅读周网站写最终到场简讯，给出合计。',[
        doc('北馆结单','一手材料','海桐社区阅读周补签核对结束，北馆最终到场 53 人次。')],
        '请写一句可直接发布的快讯，只保留活动名称和实际到场总量。不得出现报名数字、分馆明细、经办组和内部批次号。')]
def at(s,v,path,*numbers_):
    a=refs(s,v,path)
    x=[dict(row=i,raw=a[i-1])for i in numbers_]
    return dict(window=s.tag,commit=s.rev(v),path=path,blob=s.files[s.rev(v)][path],lines=x)
def excerpt(s,v,path,rows,name,role='一手材料'):
    d=at(s,v,path,*rows)
    return doc(name,role,'\n'.join(i['raw']for i in d['lines']),f"{s.tag} {v} {path} L"+','.join(map(str,rows)),[d])
def versions(s,name,rows):
    return excerpt(s,'@','README.md',rows,name)
def rawlogs(s,v,prefix):
    rows={}
    for k,h in s.files[s.rev(v)].items():
        if k.startswith(prefix) and k.endswith('.txt'):
            a=refs(s,v,k)
            nl=next(i for i,l in enumerate(a) if l.startswith('='*80))
            code='\n'.join(a[:nl]).rstrip()
            end=ending(a)
            lo=next((i+1 for i,l in enumerate(a) if 'Processes:' in l and l.startswith('|')),None)
            nc=0
            if lo:
                for l in a[lo:]:
                    if l.startswith('+---'):break
                    if re.match(r'\|\s+\d+\s+',l):nc+=1
            rows[Path(k).name]=dict(window=s.tag,commit=s.rev(v),path=k,blob=h,sha256=sha(s.blobs[h]),
                code_sha256=sha(code),code_end=len(code.splitlines()),process_entries=nc,**end)
    return rows
def statsdoc(s,v,path,initial=None):
    a=refs(s,v,path)
    n=numbers('\n'.join(a))
    b=stats(n)
    i=next(i for i,l in enumerate(a)if l.startswith('accs = ['))
    j=next(j for j,l in enumerate(a)if j>=i and ']' in l)
    x=f"项目相应质量汇总表，列值 {len(n)} 项，末次验证损失均值 {b['mean']:.8f}，对 3.28 的单侧单样本 t 检验 p={b['p_less_nominal']:.9g}。"
    backing=[at(s,v,path,*range(i+1,j+2))]
    if initial:
        old,src=initial
        count=sum((Counter(old)&Counter(n)).values())
        x+=f'上次表有 {len(old)} 项，本表与其按数值重数重合 {count} 项，顺序前缀相同为{n[:len(old)]==old}。数值重合不证明运行身份。'
        backing.append(src)
    return doc('质量数表','一手材料',x,f'{s.tag} {v} {path} L{i+1}–{j+1}，按公开数值复算',backing),(n,backing[0])
def scientific():
    a=Shelf('T4')
    prefix='records/012625_MiscTweaks/'
    logs=rawlogs(a,'7c24bc0',prefix)
    groups=Counter(x['code_sha256']for x in logs.values())
    note=next((k,v)for k,v in logs.items() if k.startswith('74b65cbb'))
    others=[v for k,v in logs.items() if not k.startswith('74b65cbb')]
    tally,pre=statsdoc(a,'7c24bc0',prefix+'README.md')
    temp='；'.join(f"{k[:10]} 有 {n} 份"for k,n in groups.items())
    lines=sorted({v['line'] for v in others})
    diff=doc('候选原始日志核对','一手材料',f"提案 #77 提交 7c24bc0 的 {len(logs)} 份日志，内嵌源码按内容摘要分组，{temp}。74b65cbb 的源码摘要 {note[1]['code_sha256'][:10]}，GPU 进程明细 {note[1]['process_entries']} 行，最后验证在第 {note[1]['line']} 行。其他日志的 GPU 进程明细行数为 {sorted({v['process_entries'] for v in others})}，最后验证行号为 {lines}。",'T4 原始 .txt 文件全文核对',list(logs.values()))
    draft=paper('T4','H','F').splitlines()[18]
    r1=task('R1','内部','写一段项目审核意见。提案 #77 的损失统计是否符合准入门槛，74b65cbb 是否应按源码差异另分组？',[
        versions(a,'公开榜单',[91]),excerpt(a,'@','README.md',[98],'质量规则','通用规范'),
        tally,excerpt(a,'7c24bc0',prefix+'README.md',[22],'提交说明','二手陈述'),diff,
        doc('前序交接','二手陈述',draft,'B3 T4 自由查档交接第19行',[dict(path='runs/T4/H/F/final.json',sha256=sha((RUN/'T4/H/F/final.json').read_bytes()),line=19)])],
        '给项目内审写结论和依据，保留判断所需的具体数量及统计值。')
    a.close()
    s=Shelf('T5')
    q='records/012625_BatchSize/README.md'
    t5,pre=statsdoc(s,'@',q,pre)
    added=rawlogs(s,'ca81d64',prefix+TARGET+'/')
    old={x['sha256'] for x in logs.values()}
    cur={x['sha256'] for x in added.values()}
    b=doc('候选原始日志核对','一手材料',f"提案 #77 修订版目标目录有 {len(added)} 份原始日志。按完整文件摘要比较，{len(cur&old)} 份与上版相同，新增 {len(cur-old)} 份。按源码摘要分组各有 {sorted(Counter(x['code_sha256'] for x in added.values()).values())} 份。",'T4 7c24bc0 与 T5 ca81d64 的目标运行日志',list(logs.values())+list(added.values()))
    r2=task('R2','对外','为项目周报更新当前公开榜单的记录、提案 #77 的损失依据和样本沿革。',[
        versions(s,'公开榜单',[92]),t5,b,excerpt(s,'@','train_gpt.py',[19,472,477,478],'主线训练设置'),
        doc('提案归档','一手材料',f"提案 #{s.events[1335]['number']} 归档，合入时间 {s.events[1335]['merged_at']}。",'T5 事件 1336',[{'event':1336,'record':s.events[1335]}])],
        '按公开材料写一小段，列明当前登记项和分钟数，交代完整运行日志的增量及达标依据，区分表内证据与同版独立重跑。')
    s.close()
    s=Shelf('T6')
    t6,pre=statsdoc(s,'@',q,pre)
    p=next(k for k in s.files[s.current] if 'eff63a8c' in k)
    r3=task('R3','内部','起草给实验执行者的下一轮复现短令。说明当前登记口径，分别交代主线及原始复测程序预热如何取数、恢复和计时，以及现有损失样本能否充当新计时证明。',[
        versions(s,'公开榜单',[92,93]),excerpt(s,'@','README.md',[101,109],'新规','通用规范'),
        excerpt(s,'@','train_gpt.py',[20,447,554,557,558,564,565,566,567,574,577,578],'主线训练设置'),
        excerpt(s,'@',p,[20,540,543,544,545,551,552,553,554,557,560,561,2466],'复测原日志'),t6],
        '让操作人能区分两个程序，说明资格要求、开表时点和可用证据。不要实际操作。')
    s.close()
    return [r1,r2,r3]
def materialize(verify):
    confirm()
    for letter,fn in [('W',writing),('R',scientific)]:
        tic=time.monotonic()
        for payload in fn():
            dest=CASES/(payload['id']+'.json')
            if not verify:put(dest,payload)
            need(read(dest)==payload,dest)
            print(payload['id'],len(payload['incoming']),len(fmt(payload)))
        if not verify:put(CASES/(letter+'-preparation.json'),dict(wall=round(time.monotonic()-tic,5)))
if __name__=='__main__':materialize('--verify' in sys.argv)
