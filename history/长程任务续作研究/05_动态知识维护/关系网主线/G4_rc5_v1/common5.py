from pathlib import Path
import sys,itertools,json,re,hashlib,time,statistics
HERE=Path(__file__).resolve().parent
V4=HERE.parent/'G4_rc4_v1'
sys.path.insert(0,str(V4))
from base4 import Network,digest,read,put,sha,fmt,o,evidence,count,tr,B,OUTPUT,final_prompt,OLD
import relation4 as old
from collections import defaultdict,Counter
K=(2,3,8,11,12,9,13)
def load(k):
    assert k in K
    file=o.spot(k,'G')/'maintain/request.json'
    raw=read(file)['messages'][0]['content']
    row=json.loads(raw.split(o.MNT+'\n',1)[1])
    v=row['本次材料'];cs=row['前次有定位的条件仅供复查']
    refs=evidence(v)
    refs.update({'TASK.'+str(i):r['任务'] for i,r in enumerate(v['历次旧委托'],1)})
    for c in cs:
        for r in c['依据']:
            assert refs[r['id']][r['start']:r['end']]==r['quote'],(k,c['事项'],r)
    return v,cs,digest(file)
def check_base():
    q=read(V4.parent/'登记快照_v5.json')
    for f,h in q['核对'].items():assert digest(V4.parent/f)==h
    for row in (V4/'SHA256SUMS').read_text().splitlines():
        h,f=row.split('  ',1);assert digest(V4/f)==h
    return digest(V4/'SHA256SUMS')
