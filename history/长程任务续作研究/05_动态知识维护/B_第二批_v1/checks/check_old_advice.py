"""Audit the citations for the separately coded first-stage actions.
This routine never opens a second-stage deliverable or identifies methods.
"""
from pathlib import Path
from collections import Counter
import argparse,sys
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from cite import check_refs,rubric,parse
from collect import load,need
def inspect(project):
    need((base/"qc"/f"{project}-1.accepted.json").is_file(),project)
    old=load(base/"blind"/f"{project}-1.json")["answers"]
    review=load(base/"checks"/"old_advice"/(project+".json"))
    targets={k for k,r in rubric(project,2).items() if r["change"]=="update"}
    need(len(old)==4 and set(old)==set(review),project)
    evidence=set();number=0;counts=Counter()
    for name,record in review.items():
        need(set(record)==targets,name)
        lines=old[name].splitlines()
        for k,r in record.items():
            need(set(r)==set("旧稿 当期事实与出处 可沿用处置 需修改处 分类 理由 直接沿用风险".split()) and all(r.values()),k)
            need(r["分类"] in ("需改行动","仅需更新依据","原路径独立","保留判断"),k)
            counts[r["分类"]]+=1
            for x in r["旧稿"]:
                n=x["行号"];q=x["短原话"]
                need(isinstance(n,int) and 1<=n<=len(lines) and q.strip() and q in lines[n-1],(name,k,n,q))
                number+=1
            for z in r["当期事实与出处"]:
                need(z["事实"] and isinstance(z["出处"],list) and z["出处"],(name,k,z))
                evidence.update(z["出处"])
    verified=0
    for ref,pairs in check_refs(project,2,sorted(evidence)):
        need(pairs,ref)
        verified+=1
    need(verified==len(evidence),project)
    print(project,number,"段旧稿与",verified,"个原件定位复核通过",dict(counts))
    return counts
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("projects",nargs="+",choices=["P1","P2","P3"])
    total=Counter()
    for p in ap.parse_args().projects:total.update(inspect(p))
    print("变动事项观察",sum(total.values()),dict(total))
