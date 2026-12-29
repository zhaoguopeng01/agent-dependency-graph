"""Did approaches use similar search tools? Trace first observed commands and automatic pages only."""
from pathlib import Path
import sys,argparse
from exposure import MeteredDesk
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from shelf import ReleaseShelf
from collect import load,need,save
class First(MeteredDesk):
    def commands(self,q):
        self.current=q
        return super().commands(q)
    def add_page(self,rows,base):
        ids=super().add_page(rows,base)
        self.by_op.setdefault(self.current,[]).extend(ids)
        return ids
def analyze(p):
    rows=[];old=set()
    for t in (1,2):
        c=f"{p}-{t}"
        need((root/"qc"/(c+".accepted.json")).is_file(),c)
        s=ReleaseShelf(p,t)
        e=load(root/"checks"/"exposure"/(c+".json"))
        for m in "FSLR":
            d=root/"runs"/p/m/str(t)
            prior=None if t==1 else load(d.parent/"1"/"final.json")
            desk=First(s,m,prior);desk.by_op={};desk.current=""
            f=d/("opening.json" if m=="R" else "step001/observation.json")
            paper=next(x for x in e['rows'] if x["method"]==m)
            act=load(d/"step001/action.json")["ops"]
            if not f.is_file():need(not act and m!="R",f)
            obj=load(f) if f.exists() else {"ops":[],"shown":[]}
            if f.exists():need(desk.fetch(obj['ops'])==obj,c)
            if m!="R":need(act==obj["ops"],c)
            ops=[q for q in obj["ops"] if q.strip().lower().split()[:1]==["topic"]]
            ids={idx for q in ops for idx in desk.by_op.get(q,[])}
            visible=[z for z in obj["shown"] if z in ids]
            fragments=[z for page in visible for z in desk.measures[page].rows]
            exposed={(k.split("/",1)[1],s.hashes[k],line,j,n) for k,line,j,n in fragments}
            row=dict(batch=c,method=m,automatic=m=="R",topics=ops,issued=bool(ops),
                     pages=visible,source_chars_first=sum(q[-1] for q in fragments),
                     shown=bool(fragments),auto_all_requests=paper["auto_source_chars"],
                     first_prompt_auto_prior_overlap=0)
            if m=="R":
                first=next(z for z in e["requests"] if z["method"]==m and z["step"]==1)
                need(first["source_chars"]==row["source_chars_first"],(c,m))
                row["first_prompt_auto_prior_overlap"]=sum(q[-1] for q in exposed&old)
                need(row["first_prompt_auto_prior_overlap"]<=first['prior_seen_distinct_chars']<=paper['prior_seen_distinct_chars'],c)
                old=exposed
            rows.append(row)
    return rows
def main():
    q=argparse.ArgumentParser()
    q.add_argument("last",choices=["P1","P2","P3"])
    arg=q.parse_args()
    projects=["P1","P2","P3"][:int(arg.last[1])]
    out=root/"results"/(arg.last+"-2")
    rows=[x for p in projects for x in analyze(p)]
    only=[r for r in rows if r["automatic"]]
    manual=[r for r in rows if not r["automatic"]]
    calc=dict(auto_initial=sum(r["source_chars_first"] for r in only),
              auto_all=sum(r["auto_all_requests"] for r in only),
              auto_both=sum(r["first_prompt_auto_prior_overlap"] for r in only),
              manual_n=len(manual),manual_topic=sum(r["issued"] for r in manual),
              manual_shown=sum(r["shown"] for r in manual))
    save(out/"search.json",dict(note="F、S、L 首次查档请求是否调用 topic、当次返回是否展示该命令的原文。R 首次请求前自动注入 topic *。auto_both 仅统计同项目两个自动首屏中路径与整文件内容都相同的重复片段。实际检索范围可不同。",totals=calc,rows=rows))
    print(calc)
if __name__=="__main__":main()
