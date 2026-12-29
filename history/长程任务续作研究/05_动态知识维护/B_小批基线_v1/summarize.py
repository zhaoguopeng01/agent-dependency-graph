"""Paired, descriptive summaries for the one development project, based on signed reviews."""
from collections import Counter
import argparse, csv, io, json
from pathlib import Path
from review import KEY, rule, HERE, QC, read, put, digest, check, pairs, grade, consensus, confirm, PERIODS

NAMES = {"F":"自主查档","S":"滚动摘要","L":"逐事项最新记录","R":"相关原文重读"}
FULL={"scope":"工作范围","stage":"阶段决定","review":"编辑条件","close":"拒绝时关闭","construct":"单次构造"}
DEST=HERE/"results"

def grounded(v):
    return v["semantic"]=="ok" and v["trace"]=="supported"

def rows(n):
    confirm()
    positions, handoffs=[],[]
    previous={}
    for t in range(1,n+1):
        period=rule(t)
        release=read(QC/f"release{t}.json")
        check(release["stage"]==t and release["status"]=="verified","未验收")
        for f,s in release["files"].items():check(digest(HERE/f)==s,f)
        decisions=read(QC/f"resolved{t}.json")
        ratings=pairs(t)
        check(decisions["decisions"]==consensus(t,read(HERE/"ratings/裁定"/f"{t}.json")["decisions"]),
              "裁查记录不一致")
        audit=read(HERE/"audit/results"/f"批次{t}.json")
        for m in NAMES:
            info=decisions["methods"][m]
            ident=info["id"]
            received=read(HERE/f"runs/{m}/{t}/final.json")
            delivery=audit["methods"][m]
            doc=decisions["decisions"][ident]
            check(received["cost"]==delivery["cost"],"计费记录")
            check(info["status"]==grade(doc,period["required"],info["valid"]),"验收状态")
            record=dict(stage=t,period=PERIODS[t-1],method=m,identifier=ident)
            test=dict()
            for skip,tag in [("scope","no_scope"),("close","no_early_close")]:
                omitted=[k for k in period["required"] if k!=skip or (skip=="close" and t>=4)]
                test[tag]=int(grade(doc,omitted,info["valid"])=="pass")
            handoffs.append(dict(**record,status=info["status"],passed=int(info["status"]=="pass"),
                                 semantic_pass=int(info["valid"] and not doc["critical"] and
                                            all(r["semantic"]=="ok" for r in doc["items"].values())),
                                 critical=len(doc["critical"]),judges_agree=int(info["reader"]["A"]==info["reader"]["B"]),
                                 **test,calls=delivery["calls"],elapsed=delivery["calendar_seconds"],
                                 files=delivery["visible"]["files"],lines=delivery["visible"]["lines"],
                                 notes_chars=delivery["notes_chars"],handoff_chars=delivery["handoff_chars"],
                                 max_prompt=delivery["longest_prompt_tokens"],**delivery["cost"]))
            for k in period["required"]:
                v=doc["items"][k]
                role="initial" if t==1 else ("update" if k in period["new"] else "keep")
                old=previous.get((m,k))
                if role=="keep":check(old is not None,"保留项遗漏上期")
                a,b=(ratings[r][ident]["items"][k] for r in ("A","B"))
                positions.append(dict(**record,role=role,key=k,semantic=v["semantic"],trace=v["trace"],
                         ok=int(v["semantic"]=="ok"),grounded=int(grounded(v)),
                         prior_grounded=None if old is None else int(grounded(old)),
                         prior_semantic=None if old is None else old["semantic"],
                         agree_semantic=int(a["semantic"]==b["semantic"]),
                         agree_trace=int(a["trace"]==b["trace"]),reason=v["why"]))
                previous[m,k]=v
    return positions,handoffs

def group(points,docs):
    d={k:sum(r[k] for r in docs) for k in ("passed","semantic_pass","no_scope","no_early_close",
          "judges_agree","critical","calls","input","output","total","reason","cached","retries")}
    d.update(n=len(docs),max_prompt=max(r["max_prompt"] for r in docs),
             wall=round(sum(r["wall"] for r in docs),4),elapsed=round(sum(r["elapsed"] for r in docs),6))
    for band in ["all","initial","keep","update"]:
        sub=[p for p in points if band=="all" or p["role"]==band]
        d[band]=dict(n=len(sub),**{k:sum(p[k] for p in sub)
                                  for k in ("ok","grounded","agree_semantic","agree_trace")})
    stable=[p for p in points if p["role"]=="keep"]
    for mode in ("semantic","grounded"):
        prior=[p for p in stable if (p["prior_semantic"]=="ok" if mode=="semantic" else p["prior_grounded"])]
        other=[p for p in stable if p not in prior]
        key="ok" if mode=="semantic" else "grounded"
        d[mode+"_retention"]=dict(eligible=len(prior),lost=sum(not p[key] for p in prior),
                                  already_missing=len(other),recovered=sum(p[key] for p in other))
    d["categories"]={k:dict(Counter((p["semantic"]+"/"+p["trace"]) for p in points if p["key"]==k))
                     for k in FULL}
    return d

def export(p,rows):
    buf=io.StringIO()
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    data=buf.getvalue().encode("utf-8-sig")
    if p.exists():check(p.read_bytes()==data,str(p))
    else:
        with p.open("xb") as f:f.write(data)

def summarize(n):
    values,reports=rows(n)
    summary={m:group([p for p in values if p["method"]==m],[r for r in reports if r["method"]==m]) for m in NAMES}
    total=group(values,reports)
    meter=read(HERE/f"audit/results/批次{n}.json")
    check(total["calls"]==meter["cumulative_calls"] and
          all(total[k]==v for k,v in meter["cumulative"].items()),"与独立原始审计不符")
    check(total["all"]["n"]==4*sum(len(rule(i)["required"]) for i in range(1,n+1)),"分母")
    folder=DEST/f"至第{n}批"
    folder.mkdir(parents=True,exist_ok=True)
    put(folder/"summary.json",dict(stage=n,groups=summary,total=total))
    export(folder/"handoffs.csv",reports)
    export(folder/"judgments.csv",values)
    print("交接 语义及支持 词元 请求秒")
    for m,s in summary.items():
        print(m,s["passed"],s["all"]["ok"],s["all"]["grounded"],s["total"],s["wall"])
    for p in values:
        if not p["grounded"]:print(p["method"],p["stage"],p["key"],p["semantic"],p["trace"],p["reason"])
    return summary,total

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("stage",type=int,choices=range(1,6))
    summarize(p.parse_args().stage)
