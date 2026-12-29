"""Independent counts from the archived source-side case records and sealed projections."""
from collections import Counter
import json,sys,hashlib,math
from pathlib import Path
BASE=Path(__file__).resolve().parent
sys.path[:0]=[str(BASE),str(BASE.parent/"StateChangeBench正式评测")]
import scb
scb.setup("score",None)
from evaluation import pinned,write
from sg.inputs import demand
from sg.workbench import ORIGINAL,PAPER_SHA

here=scb.LAB/"G55-SCB-SOLO-001"
d=here/"原始记录"
pack=json.loads(pinned(d/"sealed_readout.json",sys.argv[1]))
score=json.loads((here/"offline-assessment.json").read_bytes())
demand(score["sealed_readout_sha256"]==sys.argv[1],"Readout mismatch")
folders=[d/"G55-only",d/"native-continuation"]
logs={}
for folder,field in zip(folders,("first_seal","continuation_seal"),strict=True):
    seal=json.loads(pinned(folder/"seal.json",pack[field]))
    for m in seal["rows"]:
        name=m["case_id"]
        events=[json.loads(s) for s in pinned(folder/(name+".jsonl"),m["ledger_sha256"]).splitlines()]
        logs.setdefault(name,[]).extend(events)
items={r["case_id"]:r for r in map(json.loads,pinned(ORIGINAL,PAPER_SHA).splitlines())}
depths={0:"D0",1:"D1",2:"D2",3:"D3+"}
independent={}
for variant,preds in pack["views"].items():
    totals={k:Counter() for k in depths.values()}
    lookup={x["case_id"]:x for x in preds}
    found=[]
    roots=[]
    for cid,row in items.items():
        states={x["state_id"]:x["evidence_id"] for x in row["old_states"]}
        targets=set(row["gold_propagated_invalidated_states"])
        direct=set(row["gold_direct_invalidated_states"])
        keep=set(row["gold_keep_states"])
        structural={row["gold_topology"]["root_state_id"]}
        group=depths[min(row["gold_topology"]["structural_depth"],3)]
        t=totals[group]
        t.update(cases=1,targets=len(targets),preserved=len(keep))
        if cid not in lookup:
            t.update(free=len(targets),free_keep=len(keep),other=len(states.keys()-targets-structural))
            continue
        e=lookup[cid]
        back={v:k for k,v in e["observations"].items()}
        demand(set(back)==set(states.values()),"Unexpected unmatched anchor")
        status={s:e["statuses"][back[obs]] for s,obs in states.items()}
        lost={s for s,o in states.items() if back[o] in e["invalidated"]}
        impact=lost-structural
        t.update(tp=len(impact&targets),fp=len(impact-targets),fn=len(targets-impact),
                 over=len(keep&lost),aligned=1,direct=len(direct),direct_hits=len(direct&lost))
        if targets:
            roots.append(dict(case_id=cid,direct_roots=len(direct),roots_flagged=len(direct&lost),
                              tp=len(impact&targets),fn=len(targets-impact),fp=len(impact-targets)))
        if variant!="explicit_text":continue
        authors={}
        actions={}
        for evt in logs[cid]:
            if evt["event"]=="request":packet=json.loads(evt["body"]["input"][1]["content"])
            if evt["event"]!="output":continue
            value=json.loads(evt["content"]).get("result")
            if not value:continue
            step=packet["step"]
            if packet["role"]=="author":authors[step]=value
            if packet["role"]=="action" and step==len(row["history"])+1:
                info={z["id"]:z for z in packet["start"]["items"]}
                for ans in value:
                    actions[info[ans["id"]]["path"]]=ans["status"]
        for s in sorted(targets):
            node=back[states[s]]
            path,line=node.split("#")
            step=int(path.split("-")[-1].split(".")[0])
            refs=[u["origins"] for u in authors[step]["uses"] if u["first"]==int(line)][0]
            old={o["path"] for o in refs if o["path"].startswith("work/")}
            via=next(u["via_prerequisite"] for u in row["gold_propagation"] if u["state_id"]==s)
            prev=back[states[via]].split("#")[0]
            found.append(dict(case_id=cid,state_id=s,depth=group,status=status[s],hit=s in lost,
                 action=actions.get(path),old_draft_cited=bool(old),prerequisite_draft_cited=prev in old))
    union=sum(totals.values(),Counter())
    panel=score["scores"][variant]
    count=panel["counts_by_target"]
    demand([union[k] for k in ("tp","fp","fn")]==[count["known_"+k] for k in ("tp","fp","fn")],
           "Recount mismatch")
    demand(union["over"]==panel["bounds"]["counts"]["observed_over"],"Over count")
    def best(t):
        return 200*(t["tp"]+t["free"])/(2*(t["tp"]+t["free"])+t["fn"]+t["fp"])
    def worst(t):
        return 200*t["tp"]/(2*t["tp"]+t["fn"]+t["free"]+t["fp"]+t["other"])
    vals=[sum(fn(totals[k])*w for k,w in [("D1",15),("D2",15),("D3+",10)])/40 for fn in (worst,best)]
    for val,key in zip(vals,["lower","upper"]):
        demand(math.isclose(val,panel["bounds"]["all_f1"][key]),"Bound mismatch")
    summary=dict(all=union,by_depth=totals,positive_target_cases=roots,
        misses_given_all_direct_flagged=sum(r["fn"] for r in roots if r["direct_roots"] and
                                          r["direct_roots"]==r["roots_flagged"]),
        false_negative_statuses=Counter(x["status"] for x in found if not x["hit"]),
        impact_f1_range=vals)
    if variant=="explicit_text":
        summary.update(targets=found,prerequisite_draft_cited=sum(x["prerequisite_draft_cited"] for x in found),
                       missed_despite_action_change=sum(x["action"]=="change" and not x["hit"] for x in found))
        print(json.dumps({k:v for k,v in summary.items() if k not in ("targets","positive_target_cases","by_depth")}))
        print(dict(Counter((x["hit"],x["action"]) for x in found)))
    independent[variant]=summary
out=here/"recount.json"
if out.exists():demand(json.loads(out.read_bytes())==independent,"Different audit")
else:write(out,independent)
