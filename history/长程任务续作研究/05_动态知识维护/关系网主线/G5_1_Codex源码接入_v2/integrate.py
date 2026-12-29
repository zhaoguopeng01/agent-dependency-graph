"""Apply scoped changes only to the separate scratch work tree after native parity."""
import sys,hashlib,re,shutil,subprocess
from pathlib import Path
here=Path(__file__).resolve().parent
p=Path(sys.argv[1])
assert p.resolve()==p and re.fullmatch('/private/tmp/g51src_[A-Za-z0-9_]+',str(p))
for line in (here/'step1.sha256').read_text().splitlines():
    h,k=line.split('  ');assert hashlib.sha256((here/k).read_bytes()).hexdigest()==h
for case in ('memory','plugin'):
    subprocess.run([sys.executable,'-I','-B',str(here/'inspect_pair.py'),'p1_'+case+'_release','p1_'+case+'_base'],check=True)
a=p/'pristine/codex-rs/core/src'
b=p/'work/codex-rs/core/src'
def patch(f,rules):
    s=(a/f).read_text()
    assert (b/f).read_text()==s
    for token,v in rules:
        assert s.count(token)==1,(token,s.count(token))
        s=s.replace(token,v)
    (b/f).write_text(s)
patch('lib.rs',[('mod model_request;','mod model_request;\nmod g51_view;')])
m='        let features = ManagedFeatures::from_configured_with_warnings('
n='        let mut memories = cfg.memories.clone().unwrap_or_default();'
patch('config/mod.rs',[(m,'''        if crate::g51_view::enabled() {
            configured_features.disable(Feature::MemoryTool);
        }
'''+m),(n,n+'''
        if crate::g51_view::enabled() {
            if features.enabled(Feature::MemoryTool) {
                return Err(std::io::Error::other("G51 conflicts with required native memory"));
            }
            memories.use_memories = Some(false);
            memories.generate_memories = Some(false);
            memories.dedicated_tools = Some(false);
            memories.dual_write = Some(false);
        }''')])
marker='            .attach_to_prompt(&mut prompt_input, &mut executed_tool_calls_by_output);'
patch('session/turn.rs',[(marker,marker+'''
        if crate::g51_view::enabled() && !guardian && !turn_context.session_source.is_non_root_agent() {
            crate::g51_view::project(
                &mut prompt_input, &sess.thread_id().to_string(), &turn_context.sub_id,
            ).await;
        }''')])
shutil.copyfile(here/'rust/g51_view.rs',b/'g51_view.rs')
