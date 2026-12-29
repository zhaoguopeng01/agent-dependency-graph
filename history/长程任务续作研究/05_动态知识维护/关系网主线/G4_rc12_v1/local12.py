"""Versioned import root. No transport or scoring on runtime imports."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
P11=HERE.parent/'G4_rc11_v1'
if str(P11) not in sys.path:sys.path.insert(0,str(P11))
from local11 import fp,fmt,sha,require,tokens,PRE,P10,read,pin,write
