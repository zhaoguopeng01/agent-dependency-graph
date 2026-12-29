"""Runtime projection. Accept exactly the four public fields. Never load labels."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PROJECT = BASE.parents[2]
BANK = PROJECT / "03_题库与标注"
SOURCE = BANK / "题面/StateChangeBench-v5.jsonl"
IDS = [f"SCB_{i:03d}" for i in range(1, 51)]

def demand(condition, message):
    if not condition:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()

def as_lines(rows):
    return b"".join(encode(item)+b"\n" for item in rows)

def validate_source(row):
    demand(isinstance(row,dict) and set(row)=={"case_id","history","new_observation","query"},
           "Unexpected runtime fields")
    demand(isinstance(row["case_id"],str) and row["case_id"].strip()
           and isinstance(row["query"],str) and row["query"].strip(),
           "Bad case ID or query")
    demand(isinstance(row["history"],list) and row["history"], "No history")
    seen = set()
    for item in [*row["history"], row["new_observation"]]:
        demand(isinstance(item,dict) and set(item)=={"id","text"} and
               all(isinstance(x,str) and x.strip() for x in item.values()),
               "Unexpected observation fields or empty text")
        demand(item["id"] not in seen, "Repeated observation ID")
        seen.add(item["id"])

def stream(row):
    """No question or future observation is sent into the historical write requests."""
    validate_source(row)
    for item in [*row["history"],row["new_observation"]]:
        yield {"case_id":row["case_id"],"observation_id":item["id"],"observation_text":item["text"]}

def inspect_input(raw, expected_hash):
    from stategraph.state.extraction_v3 import EXTRACTION_SCHEMA_V3, EXTRACTION_SYSTEM_V3
    from jsonschema import Draft202012Validator
    demand(digest(raw)==expected_hash,"Source-only file hash mismatch")
    Draft202012Validator.check_schema(EXTRACTION_SCHEMA_V3)
    demand(bool(EXTRACTION_SYSTEM_V3), "Missing extraction prompt")
    rows=[json.loads(s) for s in raw.splitlines()]
    demand([r["case_id"] for r in rows]==IDS, "Missing, duplicated or reordered cases")
    cases=[]
    for row in rows:
        requests=list(stream(row))
        cases.append({"case_id":row["case_id"],"writes":len(requests),
                      "payload_sha256":digest(as_lines(requests)),
                      "query_sha256":digest(encode(row["query"]))})
    return {"phase":"model_free_request_assembly","cases":len(rows),
            "observation_count":sum(c["writes"] for c in cases),
            "query_count":len(cases),"per_case":cases,
            "prompt_sha256":digest(EXTRACTION_SYSTEM_V3.encode()),
            "schema_sha256":digest(encode(EXTRACTION_SCHEMA_V3)),
            "source_sha256":digest(raw),"model_calls":0,"predictions_generated":0}
