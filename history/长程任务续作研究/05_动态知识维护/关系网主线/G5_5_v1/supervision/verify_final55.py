"""Independent final acceptance. Run Python 3.12 with -I -B -S; JSON only on stdout."""
import sys,io,contextlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe55 as runner
runner.setup()
from edge55 import CASES_EXTRA
from semantic_probe55 import CASES_SEM
from anchor55 import CASES_ANCHOR
from sim_probe55 import CASES_SIM
from final_probe55 import CASES_FINAL
from joint_probe55 import CASES_JOINT
from acceptance55 import CASES_MORE
from shared_header55 import CASES_CSV
suites=runner.CASES+CASES_EXTRA+CASES_SEM+CASES_ANCHOR+CASES_SIM+CASES_FINAL+CASES_JOINT+CASES_MORE+CASES_CSV
def signatures():
    files=[*HERE.glob('*.py'),HERE.parent/'simulation'/'run.py',HERE.parent/'simulation'/'simulation.py',
           HERE.parent/'g55.py',HERE.parent/'semantic55.py']
    return {str(f.relative_to(HERE.parent)):runner.sha(f) for f in files}
start=signatures()
runner.insist(len({f.__name__ for f in suites})==len(suites),'duplicate group')
out=io.StringIO()
try:
    with contextlib.redirect_stdout(out):runner.stamp(suites)
except SystemExit:
    pass
summary=json.loads(out.getvalue());summary['hashes']=start
summary['unchanged']=summary['unchanged'] and start==signatures()
print(json.dumps(summary,indent=2,sort_keys=True,ensure_ascii=False))
if not summary['unchanged'] or summary['passed']!=len(suites):raise SystemExit(1)
