"""Retrospective, answer-aware source availability only. No additional model call.
Check whether a branch and its two helper implementations were accessible using the same read tool.
"""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from collect import load,need,save
from desk import Desk,LIMIT
from shelf import ReleaseShelf
def inspect():
    need((root/"qc/P2-2.accepted.json").exists(),"requires accepted handoff")
    run=root/"runs/P2/S"
    desk=Desk(ReleaseShelf("P2",2),"S",load(run/"1/final.json"))
    log=[]
    cost=0;wall=0
    for i in (1,2):
        d=run/"2"/f"step{i:03}"
        bill=load(d/"usage.json")
        cost+=bill["input"]+bill["output"]
        wall=round(wall+bill["wall"],4)
        ob=load(d/"observation.json")
        need(desk.fetch(ob["ops"])==ob,i)
        log.append(ob)
    original,folded=desk.prompt(log,cost,wall)
    need(folded==0 and original==load(run/"2/step003/request.json")["messages"][0]["content"],"original prompt")
    name="src/libImaging/Convert.c"
    spans=["1711-1776","903-911","528-546"]
    results=[]
    for take in [1,3]:
        chosen=spans[:take]
        action=["read "+" ".join("@/"+name+":"+x for x in chosen)]
        batch=desk.fetch(action)
        rows=[i for f,i in batch['seen'] if f=="10.3.0/"+name]
        proof={1730,1732,1738,1749,1774,1775}
        if take==3:proof.update({906,530,533,543})
        need(proof<=set(rows) and not batch["queued"],action)
        results.append(dict(lookup=action,shown_lines=rows,extra_page_characters=len(batch["text"]),
              fits_beside_original=len(original)+len(batch["text"])<=LIMIT))
    obj=dict(project="P2",stage=2,method="S",measured_prompt_characters=len(original),
             measured_folded=folded,limit=LIMIT,calculations=results,
             scope="事后已知应查哪几行，仅查这些原件是否可访问、页面字符加在原请求旁是否能容纳。未运行模型，未估计新增请求计费和实际效果。")
    save(root/"checks/P2"/"access.json",obj)
    print(len(original),folded,LIMIT,[(x["extra_page_characters"],len(x["shown_lines"]),x["fits_beside_original"]) for x in results])
if __name__=="__main__":inspect()
