#!/bin/zsh
# Run each verification phase in a separate interpreter. No model or network required.
set -euo pipefail
cd "${0:A:h}"
py=../对照方法/StateGraph/.venv/bin/python
"$py" -IB offline.py audit | "$py" -IB -c 'import json,sys
r=json.load(sys.stdin)
print("old G files",r["frozen"]["migration"],"solo manifest",r["frozen"]["solo_manifest"],"sources",r["peers"])
print("implementation", r["implementation_sha256"])
print("v5 structure",r["reference"]["totals"])'
"$py" -IB offline.py inputs | "$py" -IB -c 'import json,sys
r=json.load(sys.stdin)
if (r["cases"],r["total"],r["predictions"])!=(50,256,0): raise SystemExit(1)
print("matched observations per method",r["total"],"real predictions",r["predictions"])'
"$py" -IB offline.py tests
"$py" -IB offline.py demo | "$py" -IB -c 'import json,sys
r=json.load(sys.stdin)
print("synthetic method integration", r["five_way"]["summary"])
print("synthetic trace checks",sorted(r["mechanisms"]))'
