#!/bin/zsh
# Invocation from the adapter folder. No model client or installers.
set -euo pipefail
cd "$(dirname "$0")"
sg=../../对照方法/StateGraph
py="$sg/.venv/bin/python"
prior=../../../05_实验记录/SG-ENV-001/原始记录
if (( $# == 0 )); then
    out="$(mktemp -d -t g55-scb-check)"
else
    out="$1"
    mkdir "$out"
fi
out="$(cd "$out" && pwd)"
echo "Output $out"
function verify_frozen_files() {
    (cd "$sg" && .venv/bin/python -IB verify_sources.py) > "$out/$1"
    cmp "$prior/integrity.json" "$out/$1"
}
verify_frozen_files integrity-before.json
for phase in inputs alignment integration paired; do
    "$py" -ISB check.py "$phase" > "$out/$phase.json"
done
"$py" -ISB check.py tests 2>&1 | tee "$out/tests.txt"
(cd "$sg" && .venv/bin/python -IB offline.py tests) 2>&1 | tee "$out/sg-tests.txt"
# Independent interpreter and fresh G host. Preserve both native receipts.
"$py" -ISB check.py integration > "$out/integration-repeat.json"
"$py" -ISB check.py inputs > "$out/inputs-repeat.json"
cmp "$out/inputs.json" "$out/inputs-repeat.json"
verify_frozen_files integrity-after.json
"$py" -ISB - "$out" <<'PY' | tee "$out/summary.json"
from pathlib import Path
import json,sys,hashlib
root=Path(sys.argv[1])
def read(name):
    return json.loads((root/(name+".json")).read_bytes())
a,b=read("integration"),read("integration-repeat")
def native_seals(x):
    return [stage.pop("seal") for stage in x["g"]["stages"]]
s1,s2=native_seals(a),native_seals(b)
assert all(len(set(s))==3 and all(len(v)==64 for v in s) for s in [s1,s2]) and a==b
x,y=read("inputs"),read("alignment")
assert x["cases"]==y["cases"]==50 and x["source_sha256"]==y["source_sha256"]
assert x["history_observations"]==y["old_states"]+y["history_observations_without_old_state"]==206
assert x["writes"]==x["g55_material_snapshots"]==x["sg_extraction_requests"]==256
assert x["real_predictions"]==y["actual_benchmark_predictions"]==x["comparative_stages_run"]==0
assert all(d["g_sha256"]==d["sg_sha256"]==d["restored_g_sha256"]
           and len(d["host_snapshots"])==len(d["sg_extract_requests"])==d["writes"] for d in x["per_case"])
assert read("paired")["passed"] and a["aligned"] and a["identical_fixture_counts"]
assert a["admission"]==x["admission"] and not x["admission"]["registered"]
assert read("integrity-before")==read("integrity-after")
print(json.dumps(dict(scope="offline_only",model_calls=0,benchmark_predictions=0,
    verified_G_copies=read("integrity-after")["verified_G_copies"],same_sources_as_SG_ENV_001=True,
    source_events_identical=x["writes"],source_cases=x["cases"],historical_anchors=y["old_states"],
    actual_method_alignment_on_real_cases=None,formal_registration=False,paired_synthetic_checks=True,
    input_repeat_byte_identical=True,synthetic_repeat_identical_except_native_seals=True,
    differing_native_stage_seals=sum(a!=b for a,b in zip(s1,s2,strict=True)),
    synthetic_G_reader_exchanges=len(a["g"]["transcript_hashes"]),
    synthetic_SG_reader_exchanges=len(a["sg_prefix"]),
    shared_diagnostics=["Impact-F1","Over-Inv","Under-Inv"],
    files_sha256={f.name:hashlib.sha256(f.read_bytes()).hexdigest()
                  for f in sorted([*Path(".").glob("*.py"),Path("verify.zsh")])}),
    ensure_ascii=False,sort_keys=True,indent=2))
PY
(cd "$out" && /usr/bin/shasum -a 256 *.txt *.json > SHA256SUMS && /usr/bin/shasum -a 256 -c SHA256SUMS)

