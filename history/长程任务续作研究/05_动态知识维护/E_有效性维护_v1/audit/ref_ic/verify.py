"""Offline verification of the six manually adjudicated IceCube shifts. Standard library only."""
import csv
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "data" / "asof.json"
DIGEST = "d372c906e21eb0a77c59b6494e49a755da49646aad016fbd29c9a097f6401fa9"
BOUNDS = ["2024-" + x for x in ("05-01", "05-16", "06-01", "06-16", "07-01", "07-16", "08-01")]
FIELDS = "period event action authority stream ra dec position p search external".split()
PREFIX = r"\b(?:IceCube|IC)[\s-]*(?:Cascade[\s-]*)?"
EVENT = re.compile(PREFIX + r"(\d{6}[A-Z])\b", re.I)
DECIMAL = re.compile(r"\bIceCube Alert (\d{6}\.\d+)", re.I)
# Manual review of the eight independent follow-ups for objects in these shifts.
EXTERNAL = {
    "36349": "Fermi-LAT collaboration", "36396": "GRANDMA collaboration",
    "36892": "Fermi-LAT collaboration", "36902": "Thai Robotic Telescope",
    "36894": "Einstein Probe team", "36921": "Fermi-LAT collaboration",
    "36929": "Zwicky Transient Facility", "36934": "Fermi-LAT collaboration",
}

def require(condition, detail):
    if not condition:
        raise ValueError(detail)

def events(doc):
    return {s.upper() for s in EVENT.findall(doc["title"])}

def field(pattern, doc):
    match = re.search(pattern, doc["body"], re.I | re.M)
    require(match, (doc["id"], pattern))
    return match.group(1)

def recompute(period, event, history):
    related = [d for d in history if event in events(d)]
    row = dict.fromkeys(FIELDS, "-")
    row.update(period=str(period), event=event, action="CHECK")
    for d in related:
        num, body = d["id"], d["body"]
        if num in EXTERNAL:
            require(EXTERNAL[num] in body, num)
            row["external"] = num
            continue
        # Circular 36932 starts with "he IceCube Collaboration".
        require("IceCube Collaboration" in body.splitlines()[0] and "reports:" in body.splitlines()[0], num)
        if "IceCube detected a track-like event" in body:
            require("with the direction refined to:" in body, num)
            row.update(action="TRACK", position=num,
                       stream=field(r"ICECUBE_Astrotrack_(Gold|Bronze) alert stream", d).title(),
                       ra=field(r"^RA:\s*([+-]?[\d.]+) .*J2000", d),
                       dec=field(r"^Dec:\s*([+-]?[\d.]+) .*J2000", d))
        elif "search [1] for additional track-like" in body:
            require(event in {x.upper() for x in EVENT.findall(body)}, num)
            if "IceCube-Cascade " + event in body:
                row["action"] = "CASCADE"
            else:
                require(row["action"] == "TRACK" and "/circulars/" + row["authority"] in body, num)
            row.update(search=num, p=field(r"including 2 days of data[^\n]*?p-value of (\d+\.\d+)", d))
        else:
            raise ValueError(("Unhandled Circular", num))
        if row["authority"] == "-":
            row["authority"] = num
    print(period, event, "GCNs", " ".join(d["id"] for d in related), "=>", row["action"])
    return row

def main():
    data = DATA.read_bytes()
    require(hashlib.sha256(data).hexdigest() == DIGEST, "Snapshot changed. Repeat manual adjudication.")
    docs = sorted(json.loads(data), key=lambda d: d["utc"])
    by_id = {d["id"]: d for d in docs}
    require(len(docs) == len(by_id) == 1545, "Missing or duplicated Circulars")
    for d in docs:
        datetime.strptime(d["utc"], "%Y-%m-%dT%H:%M:%S.%fZ")
    with (HERE / "gold.csv").open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        require(reader.fieldnames == FIELDS, "CSV header mismatch")
        gold = list(reader)
    expected = []
    for period, (start, end) in enumerate(zip(BOUNDS, BOUNDS[1:]), 1):
        history = [d for d in docs if d["utc"] < end]
        incoming = [d for d in history if d["utc"] >= start]
        eligible = [d for d in incoming if events(d)]
        objects = sorted({e for d in eligible for e in events(d)})
        require(len(objects) == (1, 1, 0, 1, 0, 3)[period-1], (period, objects))
        print(period, start, "to", end, "(exclusive)", "new", len(incoming),
              "eligible", len(eligible), "events", len(objects))
        expected.extend(recompute(period, e, history) for e in objects)
    require(gold == expected, ("Gold differs from source reconstruction", expected, gold))
    # Additional checks on aliases and negative cases, independent of the source reconstruction.
    scope = [d for d in docs if BOUNDS[0] <= d["utc"] < BOUNDS[-1]]
    loose = re.compile(r"\b(?:ice[ -]*cube|ic[ -]*\d|cascade|neutrino)|track-like", re.I)
    extra = {d["id"] for d in scope if loose.search(d["title"]+" "+d["body"]) and not events(d)}
    require(extra == {"36410", "36917", "36933"}, ("Recheck exclusions", extra))
    require({d["id"] for d in docs if "240714A" in (d["title"] + d["body"]).upper()}
            == {"36892", "36902", "36894"}, "Check 240714A evidence")
    require(by_id["36902"]["utc"] < by_id["36894"]["utc"], "Edit ordering changed")
    for alias, formal, other in [("36268","36283","36396"), ("36917","36918","36929"), ("36933","36932","36934")]:
        d = by_id[alias]
        trigger = field(r"trigger No (\d+)", d)
        require(DECIMAL.search(d["title"]) and not events(d), alias)
        require("_" + trigger + ".amon" in by_id[formal]["body"], formal)
        require(d["utc"] < by_id[other]["utc"], other)
    print("OK: 6 shifts, 2 empty, 6 adjudicated rows. All fields and exclusions verified.")

if __name__ == "__main__":
    main()
