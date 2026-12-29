"""额外核对同一缺陷重叠和已知项目重合。只读本目录中的结构摘要。"""
import json
from pathlib import Path
from collections import defaultdict
rows=json.loads((Path(__file__).resolve().parent/"chains_unique_metadata.json").read_text())["rows"]
sources=defaultdict(set)
for row in rows:
    keys=row["swebench_instance_ids"]
    assert len(set(keys))==len(keys)
    for k in keys: sources[k].add(row["repo"])
assert len(sources)==661 and all(len(s)==1 for s in sources.values())
assert rows[0]["swebench_instance_ids"][-2:]==rows[7]["swebench_instance_ids"][:2]
assert rows[0]["repo"]==rows[7]["repo"]=="qutebrowser/qutebrowser"
print("Verified overlapping issue positions in unique rows 0 and 7.")
known={"samuelcolvin/pydantic","pandas-dev/pandas"}
for threshold,expected in [(3,(211,78,76)),(4,(174,59,58)),(5,(141,45,45))]:
    eligible=[r for r in rows if r["repo"].casefold() not in known and r["length"]>=threshold]
    repos={r["repo"].casefold() for r in eligible}
    owners={p.split("/")[0] for p in repos}
    actual=(len(eligible),len(repos),len(owners))
    assert expected==actual
    print("Minimum length",threshold,"chains, repositories, owners",actual)
