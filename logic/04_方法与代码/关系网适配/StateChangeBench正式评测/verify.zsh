#!/bin/zsh
# Offline only. All receipts are written to a fresh destination.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
sg=../../对照方法/StateGraph
prev=../StateChangeBench
py="$sg/.venv/bin/python"
if (( $# )); then
    out="$1"
    mkdir "$out"
else
    out="$(mktemp -d -t scb-formal)"
fi
out="$(cd "$out" && pwd)"
echo "$out"
function compare_frozen_releases() {
    (cd "$sg" && .venv/bin/python -IB verify_sources.py) > "$out/$1" 2>"$out/$1.log"
    cmp "$out/$1" ../../../05_实验记录/SG-ENV-001/原始记录/integrity.json
}
compare_frozen_releases integrity-before.json
"$py" -ISB scb.py preflight > "$out/preflight.json"
"$py" -ISB scb.py integration > "$out/integration.json"
"$py" -ISB scb.py tests 2>&1 | tee "$out/tests.txt"
(cd "$prev" && "$py" -ISB check.py tests) 2>&1 | tee "$out/regression-adapter.txt"
(cd "$sg" && .venv/bin/python -IB offline.py tests) 2>&1 | tee "$out/regression-sg.txt"
"$py" -ISB scb.py integration > "$out/integration-repeat.json"
"$py" -ISB scb.py preflight > "$out/preflight-repeat.json"
cmp "$out/preflight.json" "$out/preflight-repeat.json"
# A proposed resource policy for validation only. This cannot make calls.
"$py" -ISB scb.py plan --rounds 1 --per-arm-cents 50 --max-requests 64 > "$out/example-plan.json"
if "$py" -ISB scb.py plan --rounds 1 --per-arm-cents 1 --max-requests 1 > "$out/denied-plan.log" 2>&1; then
    exit 1
fi
grep -q 'Known request exceeds budget' "$out/denied-plan.log"
compare_frozen_releases integrity-after.json
"$py" -ISB - "$out" <<'PY' | tee "$out/summary.json"
from pathlib import Path
import json,sys,hashlib
folder=Path(sys.argv[1])
def read(name):return json.loads((folder/(name+".json")).read_bytes())
p=read("preflight")
a,b=read("integration"),read("integration-repeat")
first,second=a.pop("fake_ledger_sha256"),b.pop("fake_ledger_sha256")
assert a==b and p["implementations"]==a["release"]
assert p["cases"]==p["g_formal_stops_before_first_response"]==50
assert p["stages"]==p["sg_extraction_envelopes"]==256 and p["restored"]==206
assert not p["legacy_advantage_registered"] and not p["legacy_regression_registered"]
assert p["benchmark_predictions"]==a["benchmark_predictions"]==0
assert p["model_calls"]==a["model_calls"]==a["network_requests"]==p["external_actions"]==0
assert p["verified_G_copies"]==read("integrity-after")["verified_G_copies"]==163
assert all(a[x] for x in ["same_original_replies_and_predictions","same_counts","ledger_verified_before_references"])
assert a["synthetic_checks"]["passed"] and read("example-plan")["real_requests"]==0
local={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(".").iterdir())
       if p.suffix in (".py",".zsh",".command",".json")}
print(json.dumps(dict(scope="offline_acceptance",formal_scope=p["registered_scope"],original_G_files=163,
   cases=50,events=256,restores=206,preflight_repeat_byte_identical=True,
   synthetic_rounds=2,synthetic_http_calls=sum(x["mock_messages"] for x in a["cross_over"]),
   repeat_matches_except_timing_dependent_ledger=True,model_calls=0,api_cost_usd=0,
   actual_predictions=0,api_visibility=None,credential_access=False,admission=p["mode"],
   old_registry_unchanged=True,model=a["model"]["snapshot"],files_sha256=local),
   sort_keys=True,indent=2,ensure_ascii=False))
PY
(cd "$out" && /usr/bin/shasum -a 256 *.json *.txt *.log > SHA256SUMS && /usr/bin/shasum -a 256 -c SHA256SUMS)

