"""One tiny real inference probe, no benchmark access and no credential logging."""
from pathlib import Path
import sys,json
HOME=Path(__file__).resolve().parent
sys.path.insert(0,str(HOME.parent/"StateChangeBench正式评测"))
import scb
scb.setup("access",None)
import provider
target=scb.LAB/"G55-SCB-SOLO-001/原始记录/generation.json"
request=dict(model=provider.MODEL,service_tier="default",store=False,reasoning={"effort":"none"},
    text={"format":{"type":"json_object"}},max_output_tokens=64,
    input=[{"role":"developer","content":"Return a single JSON object."},
           {"role":"user","content":'Output exactly {"ok":true}.'}])
result={"verified":False,"method":"access-check","benchmark_items":0}
try:
    with provider.session() as client:
        response=client.post(provider.ORIGIN+provider.SETTINGS["endpoint"],json=request)
    result["http_status"]=response.status_code
    if response.status_code==200:
        raw=response.json()
        result.update(usage=provider.usage(raw),returned=provider.policy_returned(raw))
        result["verified"]=(json.loads(provider.content(raw))=={"ok":True} and
                            result["usage"]["reasoning_tokens"]==0)
    else:
        err=response.json().get("error",{})
        if err.get("code") in ("insufficient_quota","invalid_api_key","model_not_found","rate_limit_exceeded",
                               "unsupported_parameter","permission_denied","unsupported_value"):
            result["code"]=err["code"]
except Exception as exc:
    result["error_type"]=type(exc).__name__
print(json.dumps(result,sort_keys=True))
sys.exit(0 if result["verified"] else 1)
