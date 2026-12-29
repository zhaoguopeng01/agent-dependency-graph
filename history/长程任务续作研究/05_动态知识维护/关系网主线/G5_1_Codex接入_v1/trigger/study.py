"""Probe a pinned public path set. Only line numbers and hashes are retained."""
from indices import raw
from pathlib import Path
import concurrent.futures,hashlib,json,re,sys
ROOT=Path(__file__).resolve().parent
PROJECTS=json.loads((ROOT/'index.json').read_bytes())
CODEX_KEYS=r'PostToolUse|post_tool_use|additional_context|trust_hook|TrustHook|hooks/list|hooks/|trust_mode|hook_trust|trusted_hash|bypass_hook|requires_trust|deferred_hook|run_post_tool|pending_input|record_conversation_items|needs_follow_up|tool_output|is_async|context_fragment|inject_items|inject_response_items'
SWE_KEYS=r'codex|TASK_QUEUE|CODEX|HTTP_PROXY|OPENAI_|HTTPS_PROXY|NO_PROXY|base_url|proxy_url|agent_version|git tag|submit|pending|run_as|permission|chatgpt'
SETS=[
('core/src/tools/registry.rs','core/src/session/turn.rs','core/src/session/inject.rs','core/src/tools/handlers/unified_exec/exec_command.rs','core/src/tools/handlers/unified_exec/write_stdin.rs','exec/src/lib.rs','hooks/src/engine/discovery.rs','hooks/src/events/post_tool_use.rs','hooks/src/engine/dispatcher.rs','tui/src/hooks_rpc.rs','config/src/hook_config.rs'),
('harness/e2e/agents/codex.py','harness/e2e/agent_runner.py','harness/e2e/container_setup.py','harness/e2e/orchestrator.py','trial_configs/codex_gpt-5.6-sol.yaml','docs/running-trials.md')]
def inspect(param):
    i,tail=param
    proj=PROJECTS[i]
    filename=('codex-rs/' if i==0 else '')+tail
    url="https://raw.githubusercontent.com/"+proj["project"]+"/"+proj["rev"]+"/"+filename
    code=raw(url)
    rows=code.decode().splitlines()
    if filename in proj['files']:
        assert hashlib.sha1(b'blob '+str(len(code)).encode()+b'\0'+code).hexdigest()==proj['files'][filename]
    match={j:row for j,row in enumerate(rows,1) if re.search(CODEX_KEYS if i==0 else SWE_KEYS,row)}
    return (filename, dict(url=url,sha256=hashlib.sha256(code).hexdigest(),lines=len(rows),hits=list(match)),match)
if __name__=='__main__':
    paths=[(i,path) for i,ps in enumerate(SETS) for path in ps]
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        rows=pool.map(inspect,paths)
        out={}
        for name,d,m in rows:
            out[name]=d
            print(name,d['lines'],flush=True)
            for j,l in m.items():print(j,l.strip()[:130])
    dest=ROOT/'static.json'
    if dest.exists():assert json.loads(dest.read_bytes())==out
    else:
        with dest.open('x') as stream:json.dump(out,stream,indent=1)
