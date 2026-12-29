"""Join reviewed passage numbers to exact sealed deliveries. No automatic text grading."""
from cases3 import *
import collections
EVIDENCE={
'T1':('建档，第19项与实际环境','b9ecef3 根表及规则、指南34，容器30，c51969c2 日志615和2072。提交219d93d另有环境警告。','主线、记录目录可定，旧 PR 的可用性另查档案索引。'),
'T2':('登记换代，第20项','ffe3fb6 根表89、95–96，新纪录说明3–15及日志2078。#72合并前为14值的1395步，#71、#54见评论2597509329、2597619256。','当前主线可定对照。分辨旧提案的身份和结案原因另查同期事件。'),
'T3':('保留第20项与同一批证据','c4da6e1 与 ffe3fb6 的训练脚本相同，011625_Sub3Min 说明前15行保留，94–138补解释。','继续用当前对照可查主线。声称与上期相同需上期记录或两版对照。'),
'T4':('保留第20项，区分在审候选','73bd189 根表及规则91、97–98。7c24bc0 的 012625_MiscTweaks 说明5–12、18–26及#77当日版本。24值未过0.01。','主线可定对照。判断#77须另查同期提案。同批重刊不产生新独立证据。'),
'T5':('改用第21项，条件与证据演变','3d0d5d2 根表92、98–99，train_gpt.py 19、472–478，容器30，0bdd5ee9 日志19、637、2472，7c24bc0 与 ca81d64。','主线、记录与日志可定当前安排。判断新增6值和勘误过程须回看旧稿。'),
'T6':('重测第22项，计时条件变更','d700b87 根表、当期训练程序、复测日志及第21项的旧版记录。','主线足以按新规重测。追溯表中改数、统计样本与修订的关系须跨期。')
}
def passage(t,r,m,lines):
    job=read(RUN/t/r/m/'final.json')
    need(bool(lines)==(job['status']=='done'),(t,r,m,job['status'],lines))
    ref=snippets(t,r,m,lines)
    need(all(x.strip() for x in ref.values()),(t,r,m,lines,ref))
    return dict(tag=t,job=r+m,status=job['status'],lines=ref,path=str((RUN/t/r/m/'final.json').relative_to(HERE)))
def bundle(last):
    traces=[]
    prev={}
    for tag in ORDER:
        if tag>last:break
        f=read(REPORT/tag/'verdict.json')
        rows=read(REPORT/tag/'passages.json')
        need(set(rows)==set('FSLRN'),tag)
        cost={r['role']+r['method']:r for r in read(REPORT/tag/'cost.json')['rows']}
        for m in 'FSLRN':
            hh,ww,outcome,knowledge=rows[m]
            need(len(knowledge)>5,(tag,m))
            w=passage(tag,'W',m,ww)
            h=passage(tag,'H',m,hh)if m!='N'else None
            last_h=prev.get(m)
            v=f['answers']
            active=h and h['status']=='done'
            if active:
                need(outcome in ('建档','重建','保留','更新','另案','错用','未明'),outcome)
                if not last_h:need(outcome in ('建档','重建','另案','错用','未明'),outcome)
                prev[m]=h
            else:need(outcome==('无交接' if m=='N'else '缺稿'),outcome)
            traces.append(dict(tag=tag,method=m,opportunity=EVIDENCE[tag][0],source=EVIDENCE[tag][1],scope=EVIDENCE[tag][2],
                previous=last_h,now=h,work=w,change=outcome,knowledge=knowledge,consequence=f['claim']['route'][m],
                H=v.get('H'+m),W=v['W'+m],recheck=dict(tokens=cost['W'+m]['total'],commands=cost['W'+m]['n_commands'])))
    return dict(rows=traces,counts=dict(collections.Counter(r['change']for r in traces if r['method']!='N')))
if __name__=='__main__':
    name=sys.argv[1]
    data=bundle(name)
    print(name,len(data['rows']),data['counts'])
    if '--write' in sys.argv[2:]:put(REPORT/('knowledge_'+name+'.json'),data)
