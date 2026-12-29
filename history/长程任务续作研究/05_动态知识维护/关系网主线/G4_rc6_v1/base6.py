from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
V5=ROOT.parent/'G4_rc5_v1'
sys.path.insert(0,str(V5))
from common5 import *
import act5,context5,fields5,directed5,run4,roles4
from copy import deepcopy
REAL=(9,13,'wrong2','wrong3')
OTHERS=(2,3,8,11,12)
TRIALS=REAL+OTHERS
def prior(k):
    # Expose only the pre-intervention state. Body and draft citations are from the previous period.
    prev,net=act5.sources(k)
    row={f:prev[f] for f in ['t','input','conditions','refs','packet']}
    return row,net
def check_parent():
    q=read(V5.parent/'登记快照_v6.json')
    for k,h in q['核对'].items():assert digest(V5.parent/k)==h
    for row in (V5/'SHA256SUMS').read_text().splitlines():
        h,f=row.split('  ',1);assert digest(V5/f)==h
    return check_base()
def signature(fs):return {f:digest(ROOT/f) for f in fs}
def same(x,y):return fmt(x)==fmt(y)
def spans(s,pat):return [[m.start(),m.end(),m.group()] for m in re.finditer(pat,s,re.I)]
def anyof(p,t):return re.search(p,t,re.I) is not None
