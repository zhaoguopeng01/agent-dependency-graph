"""Optional read-only recheck of the public source revision. No product or config access."""
import hashlib,json,subprocess
from pathlib import Path
REV='def35dcf1e9d26e96d542cbe87d9db15d088cb6b'
PATHS={
 'app-server/src/extensions.rs':['codex_memories_extension::install'],
 'app-server/src/request_processors/turn_processor.rs':['start_memories_startup_task'],
 'ext/memories/src/extension.rs':['MemoriesBackend'],
 'ext/extension-api/src/contributors.rs':['TurnLifecycleContributor','on_item_completed','on_turn_stop','TurnInputContributor','ContextualUserFragment'],
 'ext/extension-api/src/contributors/turn_input.rs':['user_input'],
 'memories/write/src/start.rs':['ephemeral'],
}
def inspect():
    result={}
    for path,keys in PATHS.items():
        url=f'https://raw.githubusercontent.com/openai/codex/{REV}/codex-rs/{path}'
        data=subprocess.check_output(['curl','--max-time','25','-fsSL',url])
        lines=data.decode().splitlines()
        loc={k:[i for i,s in enumerate(lines,1) if k in s] for k in keys}
        print(path,loc,flush=True)
        if path.endswith('contributors.rs'):
            print('\n'.join(f'{j} {line}' for j,line in enumerate(lines,1) if 'TurnInput' in line or 'ContextualUserFragment' in line or 'fn contribute(' in line))
        result[path]=dict(sha256=hashlib.sha256(data).hexdigest(),loc=loc,url=url)
    return result
if __name__=='__main__':
    value=inspect()
    assert all(all(r['loc'].values()) for r in value.values())
    p=Path(__file__).with_name('codex_check.json')
    if p.is_file():assert json.loads(p.read_bytes())==value
    else:
        with p.open('x') as stream:json.dump(value,stream,indent=1)
