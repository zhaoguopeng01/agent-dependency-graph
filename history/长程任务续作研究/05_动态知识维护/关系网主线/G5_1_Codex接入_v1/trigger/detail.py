"""Fetch selected public files. No third party executable or Python module is run."""
from study import raw,PROJECTS,ROOT,hashlib,re,json,concurrent
want={
'tui/src/hooks_rpc.rs':'64-102',
'core/src/tools/registry.rs':'1140-1160 1309-1340',
'core/src/session/turn.rs':'670-694 3730-3770',
'core/src/hook_runtime.rs':r'async fn run_post_tool_use|async fn record_additional_contexts|record_conversation_items|queue_additional|developer|context_for',
'core/src/context/hook_additional_context.rs':r'developer|context',
'core/src/tools/hook_names.rs':r'Bash|exec_command|write_stdin|apply_patch',
'exec/src/lib.rs':r'(?i)app_server|thread_start|turn_start',
'hooks/src/engine/dispatcher.rs':r'async_|is_async|run_handlers|join_all|await|background',
'hooks/src/engine/discovery.rs':'984-1006',
'hooks/src/events/post_tool_use.rs':'150-177 230-255',
'harness/e2e/agents/codex.py':'34-60 354-386 409-439 453-479',
'harness/e2e/agent_runner.py':r'(?i)proxy|fakeroot|resume_command|build_command|refresh_credentials|network|timeout_seconds',
'harness/e2e/container_setup.py':r'(?i)proxy|network|fakeroot',
'trial_configs/codex_gpt-5.6-sol.yaml':'1-21',
}
def fetch(kv):
    k,v=kv
    i=int(k.startswith(('trial_configs/','harness/')))
    proj=PROJECTS[i]
    path=('codex-rs/' if i==0 else '')+k
    uri="https://raw.githubusercontent.com/"+proj["project"]+"/"+proj["rev"]+"/"+path
    data=raw(uri)
    blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    assert proj['files'][path]==blob
    lines=data.decode().splitlines()
    if re.match('^[0-9]',v):
        keep={j for l in v.split() for a,b in [map(int,l.split('-'))] for j in range(a,b+1)}
    else:
        keep={j for j,line in enumerate(lines,1) if re.search(v,line)}
    return path,dict(url=uri,sha256=hashlib.sha256(data).hexdigest(),lines=len(lines),hits=sorted(keep)),{j:line.strip() for j,line in enumerate(lines,1) if j in keep}
def run(paths,output):
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        out={}
        for path,v,snip in pool.map(fetch,paths.items()):
            print(path)
            out[path]=v
            for j,txt in snip.items():print(j,txt[:170])
    dest=ROOT/output
    if dest.exists():assert json.loads(dest.read_bytes())==out
    else:
        with dest.open('x') as file:json.dump(out,file,indent=1)
if __name__=='__main__':run(want,'detail.json')
