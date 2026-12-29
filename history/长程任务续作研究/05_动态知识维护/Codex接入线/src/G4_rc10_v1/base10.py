"""No transport or generation. Only access the graph surface from the sealed rc9 tree."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PRE=ROOT.parent/'G4_rc9_v1'
sys.path.insert(0,str(PRE))
from revision9 import GuardedGraph9, screened_plan
from maintain9 import aliases,require,fmt,sha,fp,tokens,OPEN
