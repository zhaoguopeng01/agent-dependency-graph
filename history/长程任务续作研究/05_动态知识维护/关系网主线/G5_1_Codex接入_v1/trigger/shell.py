"""Extra checks on isolated shell metadata and proxy behavior."""
from detail import run
shell={
'core/src/tools/context.rs':r'(?i)exit_code|success_for_logging|post_tool|UnifiedExec|execcommandtooloutput|hook_command',
'core/src/tools/context_tests.rs':r'(?i)exit_code|success_for_logging|post_tool|UnifiedExec|execcommandtooloutput|hook_command',
'core/src/tools/registry.rs':r'let success|success_for_logging',
'core/src/session/turn.rs':'4284-4315',
'core/src/tools/handlers/unified_exec.rs':'126-158',
'harness/e2e/agents/codex.py':'110-159 264-302',
}
if __name__=='__main__':run(shell,'shell.json')
