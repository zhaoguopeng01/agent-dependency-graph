from pathlib import Path
import sys,subprocess
H=Path(__file__).resolve().parent
V6=H.parent/'G4_rc6_v1'
sys.path.insert(0,str(V6))
from base6 import *
import controls6,relations6,freeze6,run6
def sig(files):return {str(f):digest(H/f) for f in files}
