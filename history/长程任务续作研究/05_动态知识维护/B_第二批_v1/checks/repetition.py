"""Where source characters repeat. Diagnostic only. Requires previously verified exposure files.
Separate a re-sent log entry from newly returned but overlapping search results.
"""
import argparse,sys
from collections import Counter
from pathlib import Path
from exposure import MeteredDesk
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from shelf import ReleaseShelf
from collect import need,load,save

def one(shelf,m,stats,calls,old_seen):
    p,t=shelf.p,shelf.t
    base=root/"runs"/p/m/str(t)
    prior=load(base.parent/"1"/"final.json") if t==2 else None
    desk=MeteredDesk(shelf,m,prior)
    known=set();content=set()
    batches=[];result=[]
    for step,x in enumerate(calls,1):
        name=base/f"step{step:03}"
        need(step==x["step"] and m==x["method"],name)
        row=Counter()
        auto=m=="R" and step==1
        if auto or step>1:
            src=base/"opening.json" if auto else base/f"step{step-1:03}"/"observation.json"
            got=load(src)
            need(desk.fetch(got["ops"])==got,src)
            batch=[r for i in got["shown"] for r in desk.measures[i].rows]
            batches.append(batch)
            seen_here=set()
            for key,num,part,n in batch:
                frag=(key,num,part,n)
                same=(key.split("/",1)[1],shelf.hashes[key],num,part,n)
                if frag in seen_here:row["same_return"]+=n
                elif frag in known:row["earlier_return"]+=n
                elif same in content:row["same_file_other_version"]+=n
                elif same in old_seen:row["also_in_prior"]+=n
                else:row["first_here"]+=n
                content.add(same);seen_here.add(frag)
            known.update(seen_here)
            row["incoming"]=sum(z[-1] for z in batch)
            if auto:row["auto_first"]=row["incoming"]
        folded=load(name/"visibility.json")["folded"]
        need(x['folded']==folded and (not batches or folded<len(batches)),name)
        row["prompt_source"]=x["source_chars"]
        row["carried_log"]=sum(r[-1] for chunk in batches[folded:-1] for r in chunk)
        need(row["prompt_source"]==row["incoming"]+row["carried_log"],name)
        need(row["incoming"]==sum(row[k] for k in ("same_return","earlier_return",
            "same_file_other_version","also_in_prior","first_here")),name)
        if prior:
            size=len(prior["notes"])+len(prior["handoff"])
            row["old_initial" if step==1 else "old_resent"]=size
            row["old_reopened"]=x["old_notes_chars"]+x["old_handoff_chars"]-size
            need(row["old_reopened"]>=0,name)
        result.append(dict(step=step,**row))
    fields="prompt_source incoming auto_first carried_log same_return earlier_return same_file_other_version also_in_prior first_here old_initial old_resent old_reopened".split()
    totals={k:sum(r.get(k,0) for r in result) for k in fields}
    need(len(calls)==stats["requests"] and totals["prompt_source"]==stats["source_chars"],m)
    need(totals["carried_log"]+totals["same_return"]+totals["earlier_return"]==stats["repeat_chars"],m)
    need(totals["same_file_other_version"]==stats["same_file_chars"],m)
    need(totals["also_in_prior"]==stats["prior_seen_distinct_chars"],m)
    need(totals["first_here"]+totals["also_in_prior"]==stats["distinct_chars"],m)
    return dict(project=p,stage=t,method=m,totals=totals,details=result),content
def calculate(project):
    seen={m:set() for m in "FSLR"};rows=[]
    for n in [1,2]:
        code=f"{project}-{n}"
        need((root/"qc"/(code+".accepted.json")).is_file(),code)
        src=load(root/"checks"/"exposure"/(code+".json"))
        shelf=ReleaseShelf(project,n)
        for stats in src['rows']:
            m=stats['method']
            calls=[r for r in src['requests'] if r["method"]==m]
            r,seen[m]=one(shelf,m,stats,calls,seen[m])
            rows.append(r)
            print(code,m,*(r["totals"][k] for k in ("prompt_source","carried_log","same_return","earlier_return","same_file_other_version","also_in_prior","first_here")))
    save(root/"checks"/"repetition"/(project+".json"),dict(
        note="事后分解。字符口径同 exposure。仅计公开档案行片段。每次展示已出现过的查档批次优先计入 carried_log。首次送入的批次依次区分同批重叠、和较早批次同版重叠、与本期其他版本整文件同路径同内容、与上期同路径同内容、其余。各批指一次查档返回的所有结果页，含自动首屏。first_here 不能解释为新增事实。模型旧稿和笔记不进入这六列。重复不等于可节省。",
        rows=rows))
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("project",choices=["P1","P2","P3"])
    calculate(parser.parse_args().project)
