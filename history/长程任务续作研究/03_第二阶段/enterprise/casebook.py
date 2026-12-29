"""Join blinded votes to the already scored predictions for local inspection."""
from pathlib import Path
import json,re,hashlib
D=Path(__file__).resolve().parent
A=D/'analysis'
def read(p):return json.loads((D/p).read_text())
def escape(x):return str(x).replace('|','\\|').replace('\n',' ').replace('\r',' ')
def good(v):return '✓' if v else '×'
def number(k):return str(int(k[-4:]))
def details():
    v=read('assessment/key.json')
    parent=read('experiment.lock.json')
    child=read('reminder/lock.json')
    catalog=read('allocation.json')['tasks']
    sources=read('analysis/items.json')+read('reminder/items.json')
    ix={(r['id'],r['arm']):r for r in sources}
    assert len(ix)==189
    main=read('analysis/results.json')
    assert len(parent['judging'])==324 and len(child['review'])==54
    names={'initial':'前序','small':'小档案','full':'完整','repeat':'同输入重做','fresh':'去除前序','evidence':'附原件','reminder':'一句提醒'}
    def home(k,a):
        return 'reminder/runs/'+k if a=='reminder' else f'runs/{k}/{a}'
    def review(k,a,j):
        if a=='reminder':base='reminder/reviews/item-%03d'%child['review'].index([k,j])
        else:base='ratings/item-%04d'%parent['judging'].index([k,a,j])
        return base+'/review.json'
    contents=['# 企业交接逐案复核','',
       '每格按“严格通过／核心正确／指定后到原件出现数”排列。横杠表示初次交接尚未收到原件。每项都能下钻到两份盲评、原始请求和产物。粗体的编号是规则筛出的待核查项，需结合正文复查。','',
       '[实验报告](../企业交接验证报告.md) · [完整逐项成绩](items.csv) · [判据、原件和参考回答](../assessment/key.json) · [匿名评分原始目录](../ratings/)','']
    path=A/'cases';path.mkdir(exist_ok=True)
    for group,title in [('update','跨来源更新'),('process','跨来源流程')]:
        contents+=['## '+title,'','| 项目 | '+' | '.join(names.values())+' |','|---|'+'---:|'*len(names)]
        for k,t in sorted(catalog.items()):
            ref=v[k]
            if ref['family']!=group:continue
            display=f'[{number(k)}](cases/{number(k)}.md)'
            if k in main[group]['stable_candidates']:display='**'+display+'**'
            cols=[]
            notes=[f'# {number(k)}　{title}','','[回到逐案总表](../逐案复核.md) · [文件编号](../../allocation.json) · [验收原件](../../assessment/key.json)','',
                '本项目的工作请求见[初次交接输入](../../runs/'+k+'/initial/turn-001/request.json)。前序分支用最终标准诊断旧产物的可复用程度，不能据此评价当时是否应当知道未来。','',
                '## 指定依据','','| 文件 | 到达时点 | 所属来源 | 题名 | 正文字符数 |','|---|---|---|---|---:|']
            for doc,info in sorted(ref['docs'].items(),key=lambda z:int(z[0][1:])!=t['initial']):
                timing='初次' if int(doc[1:])==t['initial']else '后到'
                notes.append(f"| {doc} | {timing} | {info['source']} | {escape(info['title'])} | {info['size']} |")
            notes+=['','## 分支检查','','| 分支与简报 | 行动 | 调用 | 工具与附件呈现记录 | 后到原件出现 | 严格 | 核心 | 90% | 要点均值 | 两次都未通过的判据编号 |','|---|---|---:|---:|---:|---:|---:|---:|---:|---|']
            panels=[]
            for a,s in names.items():
                r=ix[k,a];p=home(k,a)
                seen='—' if a=='initial' else f"{r['new_seen']}/{r['assigned_new']}"
                cols.append(f"{good(r['ok'])} {good(r['correct'])} {seen}")
                absent=', '.join(map(str,r['missed_by_both'])) or '无'
                notes.append(f"| [{s}](../../{p}/memo.md) | [行动](../../{p}/action.json) | [{r['turns']}](../../{p}/final.json) | {r['exposed']} | {seen} | {good(r['ok'])} | {good(r['correct'])} | {good(r['practical'])} | {r['fulfilled']:.1%} | {absent} |")
                panels+=['### '+s,'',f"[原始工作请求](../../{p}/turn-001/request.json) · [完整检索轨迹与交付](../../{p}/final.json)",'']
                for idx,order in enumerate(['正序','逆序']):
                    loc=review(k,a,idx)
                    z=read(loc)
                    nums='、'.join(map(str,z['failed'])) or '无'
                    panels.append(f"- [{order}](../../{loc})　核心判断 {good(z['core'])}，行动可用 {good(z['usable'])}，实质性矛盾{'有' if z['errors'] else '无'}。未通过编号为 {nums}。")
                panels+=['']
            contents.append('| '+display+' | '+' | '.join(cols)+' |')
            notes+=['','判据编号按原始顺序从 1 开始。单次缺项和实质冲突可能不同，详见下面的评审文件。不同来源可能包含等价信息，档案中出现正文片段不能证明模型采用了它。','','## 评分与轨迹','']+panels
            (path/(number(k)+'.md')).write_text('\n'.join(notes)+'\n')
        contents+=['']
    (A/'逐案复核.md').write_text('\n'.join(contents)+'\n')
    print('case sheets',len(catalog),'submissions',len(ix))
if __name__=='__main__':details()
