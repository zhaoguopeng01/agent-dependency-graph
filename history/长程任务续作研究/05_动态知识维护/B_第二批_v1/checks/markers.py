"""Descriptive only. Which exact source rows co-occurred in model requests?
Source provenance is the visible pages, never a string found in a prior handoff.
This is not a correctness or coverage score.
"""
from pathlib import Path
import argparse,sys
from collections import defaultdict
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from cite import check_refs,rubric,parse
from collect import load,save,need,sha

def measure(project):
    name=f"{project}-2"
    marks=Path(__file__).with_name("revision_markers.json")
    pairs=load(marks)[project]
    keys=rubric(project,2)
    need({k for k,v in keys.items() if v["change"]=="update"}==set(pairs),project)
    refs=[ref for group in pairs.values() for _,ref in group]
    positions={}
    for ref,rows in check_refs(project,2,refs):
        v,f,i,j=parse(ref)
        need(i==j and len(rows)==1 and len(rows[0][1])<8000,ref)
        positions[ref]=(v+"/"+f,i)
    stamp=load(base/"qc"/(name+".technical.json"))
    receipt=base/"checks"/"receipts"/(name+".json")
    need(sha(receipt.read_bytes())==stamp["receipt"],name)
    raw=load(receipt)
    result=[]
    for m in "FSLR":
        folder=base/"runs"/project/m/"2"
        log=[load(folder/"opening.json")] if m=="R" else []
        seen=defaultdict(list)
        count=raw["methods"][m]["calls"]
        for number in range(1,count+1):
            d=folder/f"step{number:03}"
            vis=load(d/"visibility.json")
            req=load(d/"request.json")["messages"][0]["content"]
            need(len(req)==vis["characters"],(m,number))
            for batch in log[vis["folded"]:]:
                need(batch["text"] in req,"展示页正文未在请求中定位")
            lines={tuple(z) for b in log[vis["folded"]:] for z in b["seen"]}
            for ref,pos in positions.items():
                if pos in lines:
                    need(f"{pos[0]}:{pos[1]} " in req,ref)
                    seen[ref].append(number)
            if number<count:log.append(load(d/"observation.json"))
        for key,markers in pairs.items():
            (a,x),(b,y)=markers
            both=sorted(set(seen[x])&set(seen[y]))
            result.append(dict(project=project,method=m,key=key,last=count,
                    first=dict(note=a,ref=x,requests=seen[x]),
                    second=dict(note=b,ref=y,requests=seen[y]),
                    co_shown=both,co_final=count in both,
                    ever_both=bool(seen[x]) and bool(seen[y])))
    save(base/"checks"/"markers"/(name+".json"),dict(markers_sha256=sha(marks.read_bytes()),
         receipt=stamp["receipt"],note=load(marks)["_note"],rows=result))
    for row in result:
        print(project,row["method"],row["key"],row["first"]["requests"],row["second"]["requests"],
              "同屏",row["co_shown"],"末次同屏",row["co_final"])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("project",choices=["P1","P2","P3"])
    measure(p.parse_args().project)
