"""Independent transcription, source checks and expected applicability, offline only."""
import hashlib
import json
import re
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent
E = HERE.parents[2] / "E_有效性维护_v1"
source = E / "data/asof.json"
records = json.loads(source.read_bytes())
idx = json.loads((E / "bench/state6.json").read_bytes())["index"]["gw"]
all_by_id = {r["id"]:r for r in records}
assert len(records) == len(all_by_id) == 1545
# Transcribed from the original circulars, not E's status or extracted fields.
# event, BAT id, cited file key, observed probability, expected (Y/N at each
# relevant trigger), then all LVK preferred or updated file keys, in order.
TRANSCRIPT = """
S240104bl 35500 B 69.2% Y 35480:A1 35481:B0
S240109a 35550 A 67.5% N 35502:A1 35509:B0
S240421ar 36239 A 60.4% NN 36205:C1 36260:O0
S240505av 36466 B 59% Y 36397:A1 36399:B0
S240505av 36467 B 59% Y 36397:A1 36399:B0
S240507p 36468 A 100% N 36404:A1 36411:B0
S240513ei 36524 A 97% N 36461:A1 36477:B0
S240514x 36525 A 62% N 36476:A2 36483:B0
S240515m 36526 A 92% Y 36482:A1
S240525p 36570 B 100% Y 36539:A2 36540:B0
S240527fv 36571 B 100% Y 36551:A1 36554:B
S240530a 36609 O 96% Y 36572:A1 36591:O0
S240601co 36610 A 54% YN 36594:A1 36620:O0
S240615dg 36687 A2 >99% YN 36669:A2 36704:O0
S240615ea 36688 O 58% Y 36670:A2 36684:O
S240618ah 36753 A 53% N 36689:A2 36703:O0
S240621dy 36754 A >99% N 36727:A1 36733:B0
S240622h 36755 B >99% Y 36730:A2 36738:B0
S240627by 36800 A 90% YN 36772:A1 36847:B0
S240703ad 36923 B 82% Y 36816:A1 36817:B0
S240716b 36924 B 85% Y 36879:A1 36885:B1
"""
FAMILY = {"A":"bayestar","B":"Bilby","C":"cwb","O":"Bilby.offline0"}

def filename(key):
    name = FAMILY[key[0]] + ".multiorder.fits"
    version = key[1:] or None
    full = name + ("," + version if version else "")
    return name,version,full

reports = {}
seen = {}
events = {}
for row in TRANSCRIPT.strip().splitlines():
    event, k, key, coverage, expected, *refs = row.split()
    assert k not in reports
    x = all_by_id[k]
    utc = x["utc"]
    assert x["title"].strip() == f"LIGO/Virgo/KAGRA {event}: Upper limits from Swift/BAT-GUANO"
    name,version,full = filename(key)
    head = f"Swift/BAT was observing {coverage} of the GW localization probability ("
    # The version, where given, is in the href, not in the link text.
    quoted = x["body"].split(head)[1].split(") at merger time.")[0]
    assert quoted in (full, f"[{name}](https://gracedb.ligo.org/api/superevents/{event}/files/{full})"), (k, quoted)
    dupe = seen.setdefault((event,x["body"]),k)
    items = [r for r in records if re.search(r"\b"+event+r"\b",r["title"],re.I)]
    assert [r["id"] for r in items] == idx[event]
    officials = [r for r in items if r["body"].startswith("The LIGO Scientific Collaboration, the Virgo ")]
    assert [r["id"] for r in officials] == [j.split(":")[0] for j in refs]
    maps = []
    for j, (r,ref) in enumerate(zip(officials,refs)):
        m,v,f = filename(ref.split(":")[1])
        assert f"For the {f} sky map, the 90% credible region" in r["body"]
        if not j:
            assert f"The preferred sky map at this time is {f}." in r["body"]
        else:
            assert "Updated Sky localization" in r["title"]
            assert f"a new sky map, {f}," in r["body"]
        maps.append(dict(id=r["id"],utc=r["utc"],map=m,version=v))
    assert maps == sorted(maps,key=lambda m:m["utc"])
    now = [m for m in maps if m["utc"] < utc][-1]
    steps = [(k,now)] + [(m["id"],m) for m in maps if m["utc"] > utc]
    trace = [dict(id=i,official=m["id"],match=(m["map"].casefold()==name.casefold())) for i,m in steps]
    assert expected == "".join("Y" if tr["match"] else "N" for tr in trace)
    reports[k] = dict(event=event, utc=utc, map=name, version=version, coverage=coverage,
                      maps=maps, at_release=now["id"], match_at_release=trace[0]["match"],
                      match_at_end=trace[-1]["match"], trace=trace, duplicate_of=None if dupe==k else dupe)
    assert events.setdefault(event,expected) == expected
assert set(reports)=={k for ks in idx.values() for k in ks if "GUANO" in all_by_id[k]["title"].upper()}
assert set(reports)=={r["id"] for r in records if "GUANO" in r["title"].upper() and re.search(r"\bS\d{6}[a-z]+\b",r["title"],re.I)}
assert Counter(events.values())=={"Y":10,"N":6,"NN":1,"YN":3}
assert [(k,r["duplicate_of"]) for k,r in reports.items() if r["duplicate_of"]]==[("36467","36466")]
stats = dict(events=len(events), reports=len(reports), initial_matches=sum(r["match_at_release"] for r in reports.values()),
             final_matches=sum(r["match_at_end"] for r in reports.values()), 
             maps=len({m["id"] for r in reports.values() for m in r["maps"]}), event_paths=Counter(events.values()))
result = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), stats=stats,reports=reports)
out = HERE / "gold.json"
data = (json.dumps(result,indent=2,ensure_ascii=False)+"\n").encode()
if out.exists():
    assert data==out.read_bytes(), "unexpected gold drift"
else:
    out.write_bytes(data)
print(stats)
