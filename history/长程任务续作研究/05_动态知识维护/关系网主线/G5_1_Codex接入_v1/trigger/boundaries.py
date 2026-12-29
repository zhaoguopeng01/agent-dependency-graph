"""Record the edge cases of tool dispatch and stage progression."""
from detail import run
extra={
'core/src/tools/handlers/unified_exec.rs':r'post_tool|PostTool|tool_name|Bash|hook|completed|exit_code|success_for_logging',
'core/src/unified_exec/output.rs':r'post_tool|PostTool|tool_name|Bash|hook|completed|exit_code|success_for_logging',
'core/src/tools/handlers/unified_exec_tests.rs':r'post_tool|PostTool|Bash|hook',
'core/src/tools/registry.rs':'1107-1145 1334-1364',
'core/src/session/turn.rs':r'loop \{|sampling_request|pending_tool|drain|build_prompt|get_history|clone_history|for_prompt|tool_calls',
'core/src/hook_runtime.rs':'364-414 963-993',
'core/src/tools/hook_names.rs':'28-62',
'exec/src/lib.rs':r'InProcessAppServerClient::|AppServerClient::InProcess|ClientRequest::ThreadStart|ClientRequest::TurnStart|ClientRequest::ThreadResume',
'hooks/src/engine/dispatcher.rs':'161-210',
'harness/e2e/agents/codex.py':'60-77 190-218 246-268',
'harness/e2e/orchestrator.py':r'(?i)resume|build_command|get.*mount|setup_codex|install.*framework|run_agent|refresh.*credential',
}
if __name__=='__main__':run(extra,'boundaries.json')
