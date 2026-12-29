from pathlib import Path
import sys
HERE13=Path(__file__).resolve().parent
P12=HERE13.parent/'G4_rc12_v1'
sys.path.insert(0,str(P12))
from local12 import P10,P11,PRE,fp,fmt,sha,require,tokens,pin,read,write
