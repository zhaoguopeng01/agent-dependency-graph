"""Only public SWE-Milestone source files at a pinned revision. Never execute retrieved code."""
from pathlib import Path
import concurrent.futures,hashlib,json,re,subprocess,sys
ROOT=Path(__file__).resolve().parent
E=json.loads((ROOT.parent/'nav/environment.json').read_bytes())
IDX=json.loads((ROOT.parent/'trigger/index.json').read_bytes())[1]
OTH=json.loads((ROOT.parent/'trigger/static.json').read_bytes())
REV='17a8f1593e172e26b36cea15e2b30fb9536c93f5'
assert E['runner_revision']==IDX['rev']==REV
assert IDX['project']=='DeepCommit-ai/SWE-Milestone'
BASE='https://raw.githubusercontent.com/DeepCommit-ai/SWE-Milestone/'+REV+'/'
P='harness/e2e/'
ORCH=P+'orchestrator.py'
CONF=P+'config.py'
DAG=P+'dag.py'
CODEX=P+'agents/codex.py'
AGENT=P+'agent_runner.py'
YAML='trial_configs/codex_gpt-5.6-sol.yaml'
FILES=(ORCH,CONF,DAG,CODEX,AGENT,YAML)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def read(k):
    assert k in FILES
    b=subprocess.check_output(['curl','-q','-fsSL','--proto','=https','--proto-redir','=https','--compressed','--retry','1','--max-time','25',BASE+k])
    blob=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
    assert blob==IDX['files'][k],k
    if k in OTH:
        assert sha(b)==OTH[k]['sha256'] and len(b.decode().splitlines())==OTH[k]['lines'],k
    return b
def batch():
    with concurrent.futures.ThreadPoolExecutor(3) as tasks:
        return dict(zip(FILES,tasks.map(read,FILES)))
# Each tuple in a window must occur in this order. We do not save source excerpts.
PROBES={
 ORCH:{
 (1196,1223):('self._get_container_tags()', 'agent-impl-', 'self._get_tag_hash(tag)', 'processed_tags.add', 'self._handle_submission(', 'expected_tag_hash=tag_hash'),
 (1633,1647):('expected_tag_hash or self._get_tag_hash', 'current != agent_commit', 'self.dag.mark_submitted(mid)', 'self._update_task_queue_file'),
 (1691,1691):('source snapshot from tag',),
 (1757,1766):('if self.config.early_unblock:', 'self._early_unlocked_milestones.add(mid)', 'self.dag.mark_complete(mid)', 'self._update_task_queue_file('),
 (2243,2307):('self.dag.get_next_runnable()', 'self._copy_srs_for_tasks(runnable)', '/e2e_workspace/srs/{m}_SRS.md', 'output_dir / "TASK_QUEUE.md"', '"docker", "cp"', '"chmod", "444"', 'Completed task SRS files are preserved', 'We no longer remove SRS'),
 (2311,2317):('target_filename =', 'if target_filename in existing_files:', 'continue')},
 CONF:{(96,102):('"early_unblock": True',),(171,176):('def early_unblock', '.get("early_unblock", True)')},
 DAG:{(185,232):('target depends on source', 'if ms in self._submitted_milestones:', 'if dep not in self._completed_milestones:', 'runnable.append(ms)'),
 (264,276):('def mark_submitted(', 'self._submitted_milestones.add(milestone_id)')},
 CODEX:{
 (97,98):('Path.home()', '"auth.json"', 'Path.home()', '"config.toml"'),
 (163,184):('if not self.api_key:', 'if self._codex_auth_file.exists():', '/tmp/host-codex/auth.json:ro', 'if self._codex_config_file.exists():', '/tmp/host-codex/config.toml:ro'),
 (346,359):("'/tmp/host-codex/auth.json'",'if auth_src.exists():','shutil.copy2(auth_src, auth_dst)', 'Do NOT copy the host config.toml', "config_dst = codex_dir / 'config.toml'"),
 (416,416):('--dangerously-bypass-approvals-and-sandbox',),
 (462,462):('--dangerously-bypass-approvals-and-sandbox',)},
 AGENT:{(651,677):('def _refresh_codex_credentials(', 'Path.home()', 'if not host_auth.exists():', 'host_auth.read_text(', 'self._copy_host_file_to_container(host_auth,', 'if host_config.exists():', 'self._copy_host_file_to_container(host_config,')},
 YAML:{(8,10):('OAuth (ChatGPT)', 'UNIFIED_API_KEY is unset'),(20,21):('Uncomment to pin', '# agent_version: 0.144.5')}
}
def seal(sources):
    out={'revision':REV,'files':{}}
    for k,b in sources.items():
        lines=b.decode().splitlines()
        windows={}
        for (lo,hi),parts in PROBES[k].items():
            assert 1<=lo<=hi<=len(lines),(k,lo,hi,len(lines))
            frag='\n'.join(lines[lo-1:hi])
            pos=0
            hits=[]
            for p in parts:
                at=frag.find(p,pos)
                assert at>=0,(k,lo,hi,p)
                hits.append(lo+frag[:at].count('\n'))
                pos=at+len(p)
            windows[f'{lo}-{hi}']={'sha256':sha(frag.encode()),'hit_lines':hits}
        out['files'][k]={'git_blob':IDX['files'][k], 'sha256':sha(b), 'lines':len(lines), 'windows':windows}
    return out
def verify(record):
    assert record['revision']==REV and set(record['files'])==set(FILES)
    total=0
    for k,row in record['files'].items():
        assert row['git_blob']==IDX['files'][k] and re.fullmatch('[0-9a-f]{64}', row['sha256'])
        if k in OTH: assert row['sha256']==OTH[k]['sha256'] and row['lines']==OTH[k]['lines']
        assert len(row['windows'])==len(PROBES[k])
        for (lo,hi),parts in PROBES[k].items():
            w=row['windows'][f'{lo}-{hi}']
            assert re.fullmatch('[0-9a-f]{64}',w['sha256'])
            seq=w['hit_lines']
            assert len(seq)==len(parts) and seq==sorted(seq) and lo<=seq[0]<=seq[-1]<=hi<=row['lines']
            total+=1
        for p in E['runner_sources'][k].split(','):
            ends=list(map(int,p.split('-')))
            assert all(any(a<=ln<=b for a,b in PROBES[k]) for ln in range(ends[0],ends[-1]+1)),(k,p)
    assert record['files'][YAML]['lines']==21
    print('PASS',len(FILES),'files',total,'windows',sum(len(rule) for grp in PROBES.values() for rule in grp.values()),'markers')
if __name__=='__main__':
    if not __debug__:raise SystemExit('Do not use -O')
    path=ROOT/'windows.json'
    if sys.argv[1:]==['--online']:
        data=seal(batch())
        verify(data)
        if path.exists():assert data==json.loads(path.read_bytes())
        else:
            with path.open('x') as stream:
                json.dump(data,stream,indent=1,sort_keys=True)
                stream.write('\n')
    elif len(sys.argv)==1:verify(json.loads(path.read_bytes()))
    else:raise SystemExit('audit.py [--online]')
