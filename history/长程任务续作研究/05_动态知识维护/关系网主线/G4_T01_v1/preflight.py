"""Local isolated initialization; no turn or generation."""
import sys,tempfile
from pathlib import Path
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P.parents[1]/'B_第三批_执行_v1'))
import trial3 as trial
def startup():
    ident=trial.identity()
    core=trial.bridge.gpt_api.core
    with tempfile.TemporaryDirectory(prefix="g4-check-") as d:
        state=core.invoke('',ident['name'],ident['effort'],None,wd=Path(d),provider='openai',exe=core.EXE,
                          env=core.client_env(),timeout=35,init_only=True)
    assert state['ephemeral'] and state['isolated'] and not state['instruction_source_count']
    print(state)
if __name__=='__main__':startup()
