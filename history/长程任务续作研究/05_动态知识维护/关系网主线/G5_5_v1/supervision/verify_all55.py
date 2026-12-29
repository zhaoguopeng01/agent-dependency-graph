"""Run from this folder with python3.12 -I -B -S verify_all55.py, outputs JSON to stdout."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import probe55 as runner
runner.setup()
from edge55 import CASES_EXTRA
from semantic_probe55 import CASES_SEM
from anchor55 import CASES_ANCHOR
from sim_probe55 import CASES_SIM
suites=runner.CASES+CASES_EXTRA+CASES_SEM+CASES_ANCHOR+CASES_SIM
def signatures():
    files=[*HERE.glob('*.py'),HERE.parent/'simulation'/'run.py',HERE.parent/'simulation'/'simulation.py',
           HERE.parent/'g55.py',HERE.parent/'semantic55.py']
    return {str(f.relative_to(HERE.parent)):runner.sha(f) for f in files}
start=signatures()
runner.insist(len({f.__name__ for f in suites})==len(suites),'duplicate group')
runner.stamp(suites)
runner.insist(start==signatures(),'product or tests changed while verifying')
