"""Read upstream public source indexes only. Does not start either program."""
import json,subprocess,concurrent.futures
def raw(url):
    return subprocess.check_output(['/usr/bin/curl','-q','--max-time','40','--retry','2','-fsSL',url])
def info(item):
    project,ref=item
    uri=f'https://api.github.com/repos/{project}/'
    data=json.loads(raw(uri+f'git/trees/{ref}?recursive=1'))
    assert not data['truncated']
    rev=ref
    assert all(c in '0123456789abcdef' for c in rev) and len(rev)==40
    def select(s):
        if project=='openai/codex':
            return s.startswith('codex-rs/') and s.endswith('.rs') and (('hook' in s) or ('tool' in s) or ('exec/' in s) or 'turn' in s or 'session' in s or 'agent_loop' in s)
        return s.endswith(('.py','.md','.sh','.yaml')) and (any(m in s.lower() for m in ['codex','agent','proxy','run','queue','trial','harness','docker','readme']))
    files={v['path']:v['sha'] for v in data['tree'] if v['type']=='blob' and select(v['path'])}
    return dict(project=project,rev=rev,files=files)
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        items=list(pool.map(info,[('openai/codex','def35dcf1e9d26e96d542cbe87d9db15d088cb6b'),('DeepCommit-ai/SWE-Milestone','17a8f1593e172e26b36cea15e2b30fb9536c93f5')]))
    from pathlib import Path
    dest=Path(__file__).resolve().with_name('index.json')
    if dest.exists():assert json.loads(dest.read_text())==items
    else:
        with dest.open('x') as file:json.dump(items,file,indent=1)
    for i in items: print(i['project'],i['rev'],len(i['files']))
