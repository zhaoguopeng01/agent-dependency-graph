"""Local separation between prediction sealing and independent scoring.

A SHA-256 receipt detects changed files if stored separately. It does not authenticate
the author of a record. Adapters must not import the gold reader at inference time.
"""
import json
from .inputs import IDS, demand, digest, as_lines, encode

def verify_roster(rows, plan):
    demand(set(plan)=={"source_sha256","method","configuration_sha256","run_ids","case_ids"},
           "Missing or unknown plan fields")
    for key in ("source_sha256","configuration_sha256"):
        value=plan[key]
        demand(isinstance(value,str) and len(value)==64 and set(value)<=set("0123456789abcdef"),
               "Invalid manifest hash")
    demand(isinstance(plan["method"],str) and plan["method"].strip(),"Missing method")
    for key in ("case_ids","run_ids"):
        vals=plan[key]
        demand(isinstance(vals,list) and vals and all(isinstance(s,str) and s.strip() for s in vals)
               and len(vals)==len(set(vals)),"Invalid roster")
    pairs=[(x["case_id"],x["run_id"]) for x in rows]
    expected={(c,r) for c in plan["case_ids"] for r in plan["run_ids"]}
    demand(set(pairs)==expected and len(pairs)==len(expected),"Incomplete or duplicated run")
    demand(all(x.get("method")==plan["method"] and
               x.get("configuration_sha256")==plan["configuration_sha256"] and
               x.get("source_sha256")==plan["source_sha256"] for x in rows),
           "Mixed methods, sources or configuration")
    for x in rows:
        demand(not any(k.startswith("gold") for k in x),"Unexpected label fields")
        demand("failure" not in x,"Failure records must be retained separately, no partial batch score")

def seal(folder, plan, predictions):
    """Write a new batch once. Keep the returned receipt hash in the run ledger."""
    verify_roster(predictions,plan)
    payload=as_lines(predictions)
    receipt=encode({"plan":plan,"prediction_sha256":digest(payload)})+b"\n"
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"predictions.jsonl").write_bytes(payload)
    (folder/"receipt.json").write_bytes(receipt)
    return digest(receipt)

def verify(folder, plan, receipt_hash):
    receipt=(folder/"receipt.json").read_bytes()
    demand(digest(receipt)==receipt_hash,"Receipt changed")
    manifest=json.loads(receipt)
    demand(manifest["plan"]==plan,"Mismatched plan")
    raw=(folder/"predictions.jsonl").read_bytes()
    demand(digest(raw)==manifest["prediction_sha256"],"Predictions changed after sealing")
    rows=[json.loads(s) for s in raw.splitlines()]
    verify_roster(rows,plan)
    return rows

def evaluate(folder,plan,receipt_hash):
    """For a complete, sealed v5 batch only. Reject ambiguity, never impute missing cases."""
    predictions=verify(folder,plan,receipt_hash)
    from .workbench import materialize, ORIGINAL, SOURCE
    from .gold import make_gold
    from .align import align, AlignmentError
    from .metrics import score
    demand(plan["case_ids"]==IDS,"Expected exact v5 case order")
    demand(plan["source_sha256"]==digest(SOURCE.read_bytes()),"Input mismatch")
    materialize(False)
    references=[json.loads(x) for x in ORIGINAL.read_bytes().splitlines()]
    by_id={x["case_id"]:x for x in references}
    aligned,errors=[],[]
    for row in predictions:
        try:
            aligned.append(align(by_id[row["case_id"]],row))
        except AlignmentError as err:
            errors.append(dict(case_id=err.case_id,run_id=err.run_id,code=err.code))
    report={"plan":plan,"receipt":receipt_hash,"alignment_errors":errors,
            "label":"local evaluation, not an official paper run","scores":None}
    if not errors:
        report["scores"]=score(make_gold(references),aligned)
    return report
