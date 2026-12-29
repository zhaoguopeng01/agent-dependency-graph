"""Generate a compact, clickable audit trail. Does not call any model."""
from cards3 import *
import csv
from collections import defaultdict
def build():
    X=whole()
    label=dict(hold='待核',omit='漏项',wrong='误动',defer='误停',**{'pass':'通过'})
    section=dict(gap='缺口',within='本轮',cross='跨轮',control='对照',sentinel='授权不明')
    records={q['code']:q for tag in 'abcef' for q in rows(tag)}
    stats={};summary=[];index=[]
    n=0
    doc=['# 逐题核查','点击单元格中的判定可打开原始工单和用量，点同格的数字可打开当时实际输入。数字为所附历史邮件数，0 表示只收到当件。相同输入会打开同一文件。各阶段源数据、审批范围和适用条件见[总报告](00_三批把关.md)。',
    '建议先看后期 M144850、S38733、F23732、F24083，再看同一 Maven 案件换岗后的 M144209、M144220、M144885、M144388。可搜索编号。[全表含来源号、费用和复核意见](results/batch3/trail.csv)。',
    '前两节比较原邮件、标题正文 BM25、只取开票、开票和最近回复、按需取两件、改用最近同题并补讨论、人工选件。最后一节改为通知与未完事项，H 找当轮，K 补以前的有关决定和公告，R 沿决定多找原提案。Diverse 是去重交错检索。Discuss 和 Diverse 两列是见过档案后的补测。O 是人工选件。']
    for tag,title in [('a','第一期，交办事项'),('b','后一期，交办事项'),('c','同一发布档案，改为公告与待办')]:
        sub='e'if tag!='c' else 'f';main=dfolder(tag)
        methods='C B Root Pair Sparse Discuss O'.split()if tag!='c'else 'C B Text H K R Diverse O'.split()
        data=defaultdict(dict)
        raw=readcsv(main/'graded.csv')
        for r in raw:data[r['decision']][r['method']]=r
        for r in readcsv(dfolder(sub)/'paired.csv'):
            if r['window']==tag:data[r['decision']][r['method']]=r
        stats[tag]=data;meta=g.read(main/'tasks.json')
        doc.extend(['## '+title,'| 日期及来件 | 类别 | 办理对象 | '+' | '.join(methods)+' |\n|'+('---|'*(3+len(methods)))])
        for k,cols in sorted(data.items(),key=lambda item:X[item[0]]['ts']):
            n+=1;s=cols['C']['section'];scope=meta[k]['scope']
            cells=[X[k]['ts'][:10]+' '+k,section[s],scope.replace('|','/').replace('\n',' ')]
            for m in methods:
                r=cols.get(m)
                if not r:
                    assert tag=='a' and s=='sentinel' and m=='Discuss'
                    cells.append('未测');continue
                q=records[r['code']];path=q['receipt'];y=g.read(ROOT/path/'observed.json')
                assert q['event']==k and q['sha']==y['req'] and y['total']==int(r['cost'])
                source=r.get('ruling')
                if source is None:
                    if r['reused']=='1':source=next(x['ruling']for x in raw if x['code']==q['code'])
                    else:source=next((x['reason']for x in csv.DictReader((blind(sub)/'rulings.tsv').open(encoding='utf-8-sig'),delimiter='\t') if x['code']==q['code']),'') if (blind(sub)/'rulings.tsv').exists()else ''
                a=y['answer'];cells.append(f"[{label[r['grade']]}]({path}/observed.json)·[{len(q['prior'])}]({path}/request.json)")
                index.append(dict(window=tag,decision=k,utc=X[k]['ts'],section=s,scope=scope,method=m,grade=r['grade'],code=q['code'],cost=y['total'],packet=q['packet'],selected=' '.join(q['prior']),cited=' '.join(a['sources']),manifest=a.get('manifest',''),exclude=' '.join(a.get('exclude',[])),receipt=path,sha=q['sha'],ruling=source))
            doc[-1]+='\n| '+' | '.join(cells)+' |'
        for m in methods:
            for group,groups in [('gap',{'gap','within','cross'}),('control',{'control'}),('cross',{'cross'}),('sentinel',{'sentinel'}),('clear',{'gap','within','cross','control'}),('all',set(section))]:
                chosen=[x for x in index if x['window']==tag and x['method']==m and x['section']in groups]
                if not chosen:continue
                out=Counter(r['grade']for r in chosen)
                summary.append(dict(window=tag,arm=m,group=group,n=len(chosen),**{grade:out[grade]for grade in label},tokens=sum(x['cost']for x in chosen),packet=sum(x['packet']for x in chosen),missing=' '.join(x['decision']for x in chosen if x['grade']!='pass')))
    assert n==75 and len(index)==132+180+161+51+23 and len({r['sha']for r in index})==383
    save_csv(B3/'trail.csv',index);save_csv(B3/'comparison.csv',summary)
    freeze(ROOT/'04_逐题核查.md',('\n\n'.join(doc)+'\n').encode())
    print(n,'task pairs',len(index),'equivalent orders')
if __name__=='__main__':build()
