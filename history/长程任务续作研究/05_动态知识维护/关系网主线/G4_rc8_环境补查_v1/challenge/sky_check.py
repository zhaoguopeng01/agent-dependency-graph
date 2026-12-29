"""Read only the original as-of archive. Diagnostic index for a reviewer, not model input."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import re

directory = Path(__file__).resolve().parent
source = directory.parents[2] / "E_有效性维护_v1/data/asof.json"
data = source.read_bytes()
archive = json.loads(data)
bounds = ["04-22", "04-24", "04-25", "04-26", "04-27", "05-03", "05-10"]
bounds = ["2024-" + date for date in bounds]
rows = [d for d in archive if bounds[0] <= d["utc"] < bounds[-1]]
def body(d):
    return d["title"] + "\n" + d["body"]
def lookup(regex, inp):
    return [d["id"] for d in inp if re.search(regex, body(d), re.I)]
def normalized(text):
    return re.sub(r'\s+', '', text).casefold()
def byid(key):
    return next(d for d in rows if d["id"] == key)
checks = {
    "X61":r'X61\b|source\s*61\b|120\.3245|28\.1765',
    "X61_depth":r'\b22\.46\b|\b21\.33\b',
    "hdl": r'2024\s*hdl\b|125\.4727|30\.1022',
    "hfq": r'2024\s*hfq\b|126\.2869|24\.7294|082508\.82',
    "hfr": r'2024\s*hfr\b|0841039m183535|J084103\.91',
    "hfs": r'2024\s*hfs\b|0828385m202260',
    "hfr_hfs_shared_coords":r'130\.26616|18\.59313',
    "hfs_older_times":r'2460426\.(577|582)',
    "hfr_bad_time":r'2460426\.590',
    "EP240426a":r'EP\s*240426a|2024\s*hhs\b|J08072584',
}
out = {"sha256": hashlib.sha256(data).hexdigest(),
       "description": "All circulars by UTC period incl. unrelated, diagnostics on title and body; not a task filter.",
       "batches": []}
for i, (lower, upper) in enumerate(zip(bounds, bounds[1:]), start=1):
    batch = [d for d in rows if lower <= d["utc"] < upper]
    out["batches"].append({"stage":f"T{i}", "start":lower, "end_exclusive":upper,
                           "count":len(batch), "ids":[d["id"] for d in batch],
                           "aliases": {tag:lookup(pat, batch) for tag,pat in checks.items()}})
assert len(rows) == len(set(d["id"] for d in rows)) == sum(b["count"] for b in out["batches"])
assert byid("36298")["body"].count("130.266165") == byid("36298")["body"].count("-18.593131") == 2
assert "2460426.590" in body(byid("36402")) and "2460426.590" in body(byid("36328"))
assert all(t in body(byid("36328")) and t not in body(byid("36402")) for t in ["2460426.577","2460426.582"])
assert not out["batches"][4]["aliases"]["hfr"] and not out["batches"][4]["aliases"]["hfs"]
assert "36351" in out["batches"][4]["ids"] and "36326" not in {d["id"] for d in rows}
assert all(s in normalized(body(byid("36331"))) for s in ["agnactivity", "36325", "36329"])
assert json.loads(directory.joinpath("sky_check.json").read_bytes())==out
for batch in out["batches"]:
    print(batch["stage"], batch["count"], {k:v for k,v in batch["aliases"].items() if v})
