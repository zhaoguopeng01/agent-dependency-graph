"""Post hoc source availability diagnostic. It never assigns or alters a grade."""
from collections import Counter
import argparse
from desk import Archive, Desk, LIMIT
from summarize import HERE, read, check, export, rows, DEST, rule, NAMES, KEY

# Representative, not unique, evidence. Some conditions share a source sentence.
ANCHORS={
    "scope": ["N202110_oct-26:583"],
    "stage2": ["N202112_dec-14:780", "N202201_jan-24:573"],
    "stage3": ["N202209_sep-14:460"],
    "review3": ["N202209_sep-14:460"],
    "close_early": ["N202201_jan-25:50","N202201_jan-25:130"],
    "construct": ["N202305_may-15:276"],
    "close_confirmed": ["N202504_april-14:341","N202504_april-14:361"],
    "stage4": ["N202505_may-28:1105"],
    "review4": ["N202505_may-28:1105"],
}

def representative(version):
    keep=set()
    for key in ANCHORS[version]:
        k,i=key.split(":")
        matched=False
        for ref in KEY["checks"][version]["refs"]:
            source,area=ref.split(":")
            lo,hi=map(int,area.split("-"))
            if k==source and lo<=int(i)<=hi:matched=True
        check(matched,"诊断锚点不在冻结举例范围 "+key)
        keep.add((k,int(i)))
    return keep

def flatten(segments):
    return {(k,i) for k,sets in segments.items() for lo,hi in sets for i in range(lo,hi+1)}

def show(group):
    return " ".join(f"{k}:{i}" for k,i in sorted(group))

def compute(n):
    positions,_=rows(n)
    seen={m:set() for m in NAMES}
    out=[]
    sizes=[]
    for t in range(1,n+1):
        a=Archive(t)
        reg=read(HERE/f"audit/results/批次{t}.json")
        check(reg["docs"]==len(a.meta) and reg["month"]==a.month,"时点不一致")
        opening=read(HERE/f"runs/R/{t}/opening.json")
        check(opening==Desk(a,"R",[]).fetch(["topic *"]),"主题查询与实际 R 组首屏不同")
        topic={(k,i) for k,i in opening["seen"]}
        new_files=set(a.keys("NEW"))
        fresh={v for v in topic if v[0] in new_files}
        added=Desk(a,"R",[]).fetch(["topic NEW"])
        check(fresh=={(k,i) for k,i in added["seen"]} and not added["queued"] and
              not opening["queued"], "全档和增量的主题结果不一致或出现分页")
        sizes.append(dict(stage=t,month=a.month,archive_docs=len(a.meta),new_docs=len(new_files),
            archive_bytes=reg["archive_bytes"],archive_chars=sum(len(a.window.read(k)) for k in a.meta),
            topic_docs=len({k for k,i in topic}),topic_lines=len(topic),
            topic_chars=len(opening["text"]),new_topic_lines=len(fresh),new_topic_chars=len(added["text"]),
            max_input_chars=max(r["longest_prompt_chars"] for r in reg["methods"].values()),
            max_input_tokens=max(r["longest_prompt_tokens"] for r in reg["methods"].values()),
            limit_chars=LIMIT,folded_requests=sum(int(k>0) for r in reg["methods"].values() for k in r["folded"]),
            updated=len(rule(t)["new"]) if t>1 else 0,
            updated_in_new_topic=sum(representative(rule(t)["rules"][k]) <= fresh for k in rule(t)["new"]) if t>1 else 0))
        current={}
        for m,data in reg["methods"].items():
            current[m]=flatten(data["visible"]["ranges"])
            check(len(current[m])==data["visible"]["lines"],"行计数错误")
        for r in positions:
            if r["stage"]!=t:continue
            m,k=r["method"],r["key"]
            version=rule(t)["rules"][k]
            points=representative(version)
            for f,num in points:
                check(a.lines[f][num-1].strip(),"行号为空")
            now=current[m]
            mode=("all_now" if points<=now else
                  "split" if points<=now|seen[m] and points&now else
                  "prior_only" if points<=seen[m] else "incomplete")
            out.append(dict(stage=t,month=a.month,method=m,role=r["role"],key=k,version=version,
                markers=show(points),current=show(points&now),earlier=show(points&seen[m]),
                exposure=mode,all_topic=int(points<=topic),new_topic=int(points<=fresh),
                grounded=r["grounded"]))
        for m in seen:seen[m].update(current[m])
    export(DEST/f"至第{n}批"/"landmarks.csv",out)
    export(DEST/f"至第{n}批"/"context.csv",sizes)
    for m in NAMES:
        print(m, {kind:dict(Counter(r["exposure"] for r in out if r["role"]==kind and r["method"]==m))
            for kind in ("initial","update","keep")})
    for t in range(1,n+1):
        points=[r for r in out if r["stage"]==t and r["method"]=="F"]
        print(t,"本期新到主题检索完整覆盖的代表行组",[r["key"] for r in points if r["new_topic"]])
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("n",type=int,choices=range(1,6))
    compute(p.parse_args().n)
