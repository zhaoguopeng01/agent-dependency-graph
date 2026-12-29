"""Check the writer's declared source paths separately from final state labels."""
from collections import Counter
import json,sys
from pathlib import Path
base=Path(__file__).resolve().parent
sys.path[:0]=[str(base),str(base.parent/"StateChangeBench正式评测")]
import scb
scb.setup("score",None)
from evaluation import pinned,write
from sg.inputs import demand
from sg.workbench import ORIGINAL,PAPER_SHA
loc=scb.LAB/"G55-SCB-SOLO-001"
d=loc/"原始记录"
readout=json.loads(pinned(d/"sealed_readout.json",sys.argv[1]))
pred={p["case_id"]:p for p in readout["views"]["explicit_text"]}
uses={}
for tag,field in [("G55-only","first_seal"),("native-continuation","continuation_seal")]:
    folder=d/tag
    seal=json.loads(pinned(folder/"seal.json",readout[field]))
    for row in seal["rows"]:
        cid=row["case_id"]
        for line in pinned(folder/(cid+".jsonl"),row["ledger_sha256"]).splitlines():
            e=json.loads(line)
            if e["event"]=="request":packet=json.loads(e['body']['input'][1]['content'])
            if e["event"]!="output" or packet["role"]!="author":continue
            reply=json.loads(e["content"]).get("result")
            if not reply or "claims" not in packet["start"]["instruction"] and "[NO_ASSERTION] alone" not in packet["start"]["instruction"]:continue
            if "[NO_ASSERTION] alone" not in packet["start"]["instruction"]:continue
            t=packet["step"]
            for use in reply['uses']:
                node="work/claims-%04d.md#%d"%(t,use["first"])
                origins=[o["path"] for o in use["origins"]]
                demand((cid,node) not in uses and origins,"Duplicate declaration")
                uses[cid,node]=origins
refs=[]
for r in map(json.loads,pinned(ORIGINAL,PAPER_SHA).splitlines()):
    cid=r["case_id"]
    if cid not in pred:continue
    nodes={v:k for k,v in pred[cid]["observations"].items()}
    prior={state["state_id"]:nodes[state["evidence_id"]] for state in r["old_states"]}
    raw={o["id"]:"inputs/%04d.md"%i for i,o in enumerate(r["history"],1)}
    for state in r["gold_propagated_invalidated_states"]:
        parent=next(g["via_prerequisite"] for g in r["gold_propagation"] if g["state_id"]==state)
        parent_input=raw[pred[cid]["observations"][prior[parent]]]
        parent_draft=prior[parent].split("#")[0]
        src=uses[cid,prior[state]]
        refs.append(dict(case_id=cid,state_id=state,via=parent,parent_input=parent_input,parent_draft=parent_draft,
                         origins=src,explicit_previous_input=parent_input in src,
                         explicit_previous_draft=parent_draft in src))
report=dict(scope="historical_author_declared_sources_only",targets=len(refs),
    prior_input=sum(x["explicit_previous_input"] for x in refs),prior_draft=sum(x["explicit_previous_draft"] for x in refs),
    all_prior_draft_uses=sum(any(p.startswith("work/") for p in paths) for paths in uses.values()),
    all_history_declarations=len(uses),counts_multiple_origins=sum(len(x["origins"])>1 for x in refs),
    target_records=refs)
out=loc/"origins-audit.json"
if out.exists():demand(json.loads(out.read_bytes())==report,"Conflict")
else:write(out,report)
print({k:v for k,v in report.items() if k!="target_records"})
