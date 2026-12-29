"""Read only project client version, aggregate subscription limits and local 27B metadata. Does not send prompts."""
from pathlib import Path
import json, sys, tempfile, time, urllib.request,datetime
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent.parent/'02_模型接口'))
import isolated_client as c, gpt_api
def rates():
    gpt_api.qualify()
    with tempfile.TemporaryDirectory(dir='/private/tmp') as wd:
        with c.Rpc(Path(wd),c.EXE,c.client_env(),time.monotonic()+25) as rpc:
            rpc.start()
            typ=(rpc.call('account/read',{'refreshToken':False}).get('account') or {}).get('type')
            assert typ=='chatgpt'
            rc=rpc.call('account/rateLimits/read',{}).get('rateLimits') or {}
            return {k:{f:(rc.get(k) or {}).get(f) for f in ['usedPercent','windowDurationMins','resetsAt']} for k in ['primary','secondary']}
if __name__=='__main__':
    print(datetime.datetime.now(datetime.timezone.utc).isoformat(), rates(),flush=True)
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    local=json.load(client.open('http://127.0.0.1:11434/api/tags',timeout=10))
    print([(x['name'],x['digest']) for x in local['models'] if x['name']=='qwen3.8:27b-mlx-bf16'])
    print(json.load(client.open('http://127.0.0.1:11434/api/version',timeout=10)))
