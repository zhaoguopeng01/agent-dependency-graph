"""Print rounded window use only; no account data, credentials, threads or model invocation."""
import sys,time,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'02_模型接口'))
from isolated_client import Rpc,EXE,client_env,version_guard
version_guard()
with tempfile.TemporaryDirectory()as d,Rpc(d,EXE,client_env(),time.monotonic()+35)as c:
    c.start()
    r=c.call('account/rateLimits/read',{})
    for k,s in (r.get('rateLimitsByLimitId')or {'primary':r.get('rateLimits')}).items():
        print(k,[(a.get('usedPercent'),a.get('windowDurationMins'),a.get('resetsAt'))for a in (s.get('primary'),s.get('secondary'))if a])
