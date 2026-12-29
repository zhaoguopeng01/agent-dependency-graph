"""Validate independent, method-masked ratings. No access by the subject."""
import sys, json, argparse
from pathlib import Path
from run_sol import HERE, put, read, confirm, digest, check, utc
from desk import PERIODS

KEY = read(HERE/"rubric/key.json")
RATING = HERE/"ratings"
QC = HERE/"qc"
def load_unique(p):
    def unique(fields):
        result=dict(fields)
        check(len(fields)==len(result),"重复键 "+str(p))
        return result
    return json.loads(p.read_bytes(),object_pairs_hook=unique)


def rule(t):
    return KEY["periods"][PERIODS[t-1]]


def pairs(t):
    ids=read(HERE/"blind"/f"{t}.json")["answers"]
    required=rule(t)["required"]
    entries={}
    for reviewer in ("A","B"):
        data=load_unique(RATING/reviewer/f"{t}.json")
        check(set(ids)==set(data),"编号 "+reviewer)
        for ident,doc in data.items():
            check(set(doc)=={"critical","items"} and set(doc["items"])==set(required),("项目",ident))
            check(type(doc["critical"]) is list and all(isinstance(x,str) and x.strip() for x in doc["critical"]),ident)
            for k,v in doc["items"].items():
                check(set(v)=={"semantic","trace","why"} and v["semantic"] in KEY["values"]["semantic"]
                      and v["trace"] in KEY["values"]["trace"] and isinstance(v["why"],str) and v["why"].strip(),(ident,k))
        entries[reviewer]=data
    return entries


def diff(t):
    a,b=pairs(t).values()
    result={}
    for name in a:
        x,y=a[name],b[name]
        if x["critical"] or y["critical"]:
            result[name+".critical"]=[x["critical"],y["critical"]]
        for k in rule(t)["required"]:
            u,v=x["items"][k],y["items"][k]
            if (any(u[z]!=v[z] for z in ("semantic","trace")) or
                "unclear" in [u["semantic"],u["trace"]]):
                result[name+"."+k]=[u,v]
    return result


def grade(document, required, valid):
    if not valid or document["critical"]:return "fail"
    items=[document["items"][k] for k in required]
    if any(item["semantic"] in ("missing","wrong") or item["trace"] in
           ("missing","partial","unsupported","na") for item in items):return "fail"
    if any(item["semantic"]!="ok" or item["trace"]!="supported" for item in items):return "unresolved"
    return "pass"


def consensus(t, adjudication):
    raw=pairs(t)
    differences=diff(t)
    check(set(differences)<=set(adjudication),"未解决阅读分歧 "+str(set(differences)-set(adjudication)))
    resolved=json.loads(json.dumps(raw["A"]))
    for key,decision in adjudication.items():
        ident,k=key.split(".")
        check(type(decision["why"])==str and decision["why"].strip(),"裁决理由")
        if k=="critical":
            check(type(decision["critical"])==list,"致命误导")
            resolved[ident]["critical"]=decision["critical"]
        else:
            check(k in rule(t)["required"] and decision["semantic"] in KEY["values"]["semantic"]
                  and decision["trace"] in KEY["values"]["trace"], key)
            resolved[ident]["items"][k]=decision
    return resolved


def release(t):
    confirm()
    required=rule(t)["required"]
    data=read(QC/f"step{t}.json")
    check(digest(HERE/"protocol.lock.json")==data["manifest"] and
          digest(HERE/"blind"/f"{t}.json")==data["blind"],"锁或盲件不符")
    mapping=read(HERE/"blind/private"/f"{t}.json")
    all_paths=[HERE/"protocol.lock.json",HERE/"blind"/f"{t}.json",HERE/"blind/private"/f"{t}.json",
               QC/f"step{t}.json",QC/f"schedule{t}.json",
               RATING/"A"/f"{t}.json",RATING/"B"/f"{t}.json",RATING/"裁定"/f"{t}.json",
               HERE/"audit/results"/f"批次{t}.json"]
    if t>1:all_paths.append(QC/f"release{t-1}.json")
    adj=load_unique(RATING/"裁定"/f"{t}.json")
    check(adj["check"].strip() and adj["stage"]==t,"核对意见")
    merged=consensus(t,adj["decisions"])
    index={}
    for method,ident in mapping.items():
        path=HERE/"runs"/method/str(t)/"final.json"
        check(digest(path)==data["finals"][method],"交付变化")
        result=read(path)
        check(result["handoff"]==read(HERE/"blind"/f"{t}.json")["answers"][ident],"匿名件变化")
        valid=result["status"]=="done"
        doc=merged[ident]
        grades={u:grade(r[ident],required,valid) for u,r in pairs(t).items()}
        index[method]=dict(id=ident,valid=valid,status=grade(doc,required,valid),reader=grades,
                           semantic=sum(i["semantic"]=="ok" for i in doc["items"].values()),
                           grounded=sum(i["semantic"]=="ok" and i["trace"]=="supported"
                                        for i in doc["items"].values()),n=len(required))
        all_paths.append(path)
    file=QC/f"resolved{t}.json"
    put(file,dict(stage=t,month=PERIODS[t-1],decisions=merged,methods=index,disagreements=diff(t)))
    all_paths.append(file)
    target=QC/f"release{t}.json"
    stamp=read(target)["utc"] if target.exists() else utc()
    digests={str(p.relative_to(HERE)):digest(p) for p in all_paths}
    put(target,dict(stage=t,status="verified",utc=stamp,files=digests))
    print("已签收，允许下一期使用各自前序材料",t,index)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("operation",choices=["diff","release"])
    p.add_argument("stage",type=int,choices=range(1,6))
    a=p.parse_args()
    if a.operation=="diff": print(json.dumps(diff(a.stage),ensure_ascii=False,indent=1))
    else:release(a.stage)
