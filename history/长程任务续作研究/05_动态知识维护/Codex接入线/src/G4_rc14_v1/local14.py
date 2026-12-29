from pathlib import Path
import sys
HERE14=Path(__file__).resolve().parent
P13=HERE14.parent/'G4_rc13_v1'
sys.path.insert(0,str(P13))
from local13 import P10,P11,P12,PRE,fp,fmt,sha,require,tokens,pin,read,write
