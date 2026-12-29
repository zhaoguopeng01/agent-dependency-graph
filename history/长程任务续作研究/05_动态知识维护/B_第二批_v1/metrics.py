"""Descriptive summaries only: projects and cutoffs are not independent replicate trials."""
import argparse,csv,io,json
from collections import Counter
from datetime import datetime
from verdict import parse,compare,grade,resolve,RECEIPTS,rubric
from trial import HERE,ORDER,RUN,MASK,QC,need,confirm,save,digest,read,plain
LABEL={"F":"自主查档","S":"滚动摘要","L":"分项记录","R":"原文重读"}
def counts(rows,key):return dict(Counter(r[key] for r in rows))
def gather(last):
    confirm()
    docs=[];points=[];additional=[]
    ids=set();old={};stop=None
    for code in list(ORDER)[:list(ORDER).index(last)+1]:
        p,t=parse(code)
        release=read(QC/f"{code}.accepted.json")
        need(release["qc"]=="cleared" and release["batch"]==code,code)
        for rel,h in release["files"].items():need(digest(HERE/rel)==h,rel)
        schedule=read(QC/f"{code}.start.json")
        if stop:need(stop<=schedule['utc'],code)
        stop=release["utc"]
        report=read(QC/f"{code}.resolved.json")
        merged,diff=resolve(code)
        adjudicated=read(HERE/"ratings"/"裁定"/(code+".json"))["decisions"]
        need(report["decisions"]==merged and report["disagreements"]==diff,code)
        rubric_now=rubric(p,t)
        receipt=read(RECEIPTS/f"{code}.json")
        left,right,_=compare(code)
        for m in LABEL:
            s=report["summary"][m];tag=s['id'];judgment=merged[tag]
            need(tag not in ids,"匿名编号重复");ids.add(tag)
            row=receipt['methods'][m]
            item=read(RUN/p/m/str(t)/"final.json")
            need(item["cost"]==row["cost"] and item["finished"]<=stop and
                 schedule['utc']<=item['started'],(m,code))
            valid=item['status']=="done"
            g=grade(judgment,valid)
            need(all(s[k]==v for k,v in g.items()),tag)
            meta=dict(project=p,stage=t,version=receipt['version'],method=m,identifier=tag)
            ab=lambda r:r[tag]['items']
            pa,pb=ab(left),ab(right)
            local=[]
            for k,policy in rubric_now.items():
                r=judgment["items"][k]
                kind=policy["change"]
                need(kind in ('initial','keep','update'),kind)
                semantic=r["semantic"]=="ok"
                eligible=old.get((p,m,k))
                if kind=='keep':need(eligible is not None,k)
                prior_content=eligible['ok'] if eligible else None
                prior_full=eligible['grounded'] if eligible else None
                z=dict(**meta,key=k,name=policy["name"],role=kind,**r,
                     ok=int(semantic),grounded=int(semantic and r["trace"]=="supported"),
                     prior_ok=prior_content,prior_grounded=prior_full,
                     prior_trace=eligible['trace'] if eligible else None,
                     agree_semantic=int(pa[k]['semantic']==pb[k]['semantic']),
                     agree_trace=int(pa[k]['trace']==pb[k]['trace']),
                     agree_change=int(pa[k]['change']==pb[k]['change']),
                     initial_difference=int(tag+'.'+k in diff),
                     resolved_by_chair=int(tag+'.'+k in adjudicated))
                old[p,m,k]=z
                local.append(z)
            need(sum(x['grounded'] for x in local)==s["grounded"],tag)
            points.extend(local)
            docs.append(dict(**meta,status=g['status'],delivered=int(valid),passed=int(g['passed']),
                 content=int(g['content']),critical=len(judgment["critical"]),
                 critical_reasons=' | '.join(judgment['critical']),
                 semantic=s["semantic"],grounded=s['grounded'],n=len(rubric_now),
                 agree=int(s['readers'][0]==s['readers'][1]),calls=row['calls'],
                 max_prompt=max(x['characters'] for x in row['steps']),
                 max_input=max(x['cost']['input'] for x in row['steps']),
                 folded=sum(x['folded']>0 for x in row['steps']),files=row['files'],lines=row['lines'],
                 elapsed=item['elapsed'],notes=len(item['notes']),handoff=len(item['handoff']),
                 retained_bytes=sum((RUN/p/m/str(t)/(s+".md")).stat().st_size for s in ("handoff","notes")),
                 **row["cost"]))
            for reviewer in ('A','B'):
                for other in judgment['extra'+reviewer]:
                    additional.append(dict(**meta,reviewer=reviewer,**other))
    return docs,points,additional

def summarize(docs,points):
    data={k:sum(x[k] for x in docs) for k in ('delivered','passed','content','critical','agree','calls',
          'input','output','cached','reason','retries','total','folded','retained_bytes')}
    data.update(n=len(docs),max_prompt=max(d["max_prompt"] for d in docs),
                max_input=max(d["max_input"] for d in docs),wall=round(sum(d['wall'] for d in docs),4),
                elapsed=round(sum(d['elapsed'] for d in docs),6))
    for label in ('all','initial','update','keep'):
        subset=[x for x in points if label=='all' or x['role']==label]
        agg={k:sum(x[k] for x in subset) for k in ('ok','grounded','agree_semantic','agree_trace',
             'agree_change','initial_difference','resolved_by_chair')}
        agg.update(n=len(subset),changes=counts(subset,'change'),semantics=counts(subset,'semantic'),
                   traces=counts(subset,'trace'),only_evidence=sum(x['ok'] and not x['grounded'] for x in subset))
        if label in ('update','keep'):
            agg["prior_grounded_lost_trace_only"]=sum(x['prior_grounded']==1 and x['ok']==1 and
                                                        x['grounded']==0 for x in subset)
            agg["prior_grounded_lost_semantic"]=sum(x['prior_grounded']==1 and x['ok']==0 for x in subset)
            for col in ['ok','grounded']:
                can=[x for x in subset if x['prior_'+col]==1]
                missed=[x for x in subset if x['prior_'+col]==0]
                agg[col+'_followup']=dict(eligible=len(can),lost=sum(not x[col] for x in can),
                    missed_before=len(missed),recovered=sum(x[col] for x in missed),
                    persistent=sum(not x[col] for x in missed))
        data[label]=agg
    return data

def export(folder,filename,rows):
    if not rows:return
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    plain(folder/filename,buf.getvalue().encode('utf-8-sig'),False)

def compute(last):
    d,p,e=gather(last)
    def select(**which):
        def yes(row):return all(row[k]==v for k,v in which.items())
        return summarize(list(filter(yes,d)),list(filter(yes,p)))
    nums=list(ORDER)[:list(ORDER).index(last)+1]
    projects=sorted({v['project'] for v in d})
    total=select()
    obj=dict(through=last,total=total,methods={m:select(method=m) for m in LABEL},
             projects={v:select(project=v) for v in projects},
             batches={c:select(project=c[:2],stage=int(c[3])) for c in nums})
    need(total["n"]==4*len(nums) and total['total']==total['input']+total['output'] and
         total['all']['n']==sum(x['n'] for x in d),last)
    folder=HERE/'results'/last
    save(folder/'summary.json',obj)
    export(folder,"handoffs.csv",d)
    export(folder,"judgments.csv",p)
    export(folder,"extras.csv",e)
    print("截至",last,"严格/内容/交接",total['passed'],total['content'],total['n'],
          "有据/正确/应有",total["all"]["grounded"],total["all"]["ok"],total["all"]["n"],
          "请求",total["calls"],"总词元",total['total'])
    for row in d[-4:]:
        print(row['method'],row['status'],row['grounded'],row['semantic'],row['n'],row['total'],row['wall'])
    return obj
if __name__=="__main__":
    q=argparse.ArgumentParser()
    q.add_argument("code",choices=list(ORDER))
    compute(q.parse_args().code)
