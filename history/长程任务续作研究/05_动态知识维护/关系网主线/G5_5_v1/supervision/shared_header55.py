"""Check common CSV headings, while keeping the restricted data line private."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from final_probe55 import *
def common_header():
    with series() as t:
        g=t.g
        docs={X:'id,score\nprimary,72\n',Y:'id,score\nprimary,79\n',Z:'id,score\nprimary,61\n'}
        g.publish(1,docs,'确认。')
        op(g,X);op(g,Y)
        g=t.next();g.publish(2,docs,'本期新来源。');op(g,Z)
        g=t.next();g.publish(3,docs,'收回第二来源。',access={Y:[]})
        m=g.materials(P)
        insist(set(m['sources'])=={X,Z},'shared headings hid distinct current CSV rows')
        insist(g.visible_read(W,P)=='Stop','new calculation suppressed')
        denied(lambda:g.visible_read(W,P,stage=1),'old calculation leaked despite revoked source')
        denied(lambda:g.visible_read(Y,P),'private CSV')
        insist('primary,79' not in dumped(m) and 'Ready' not in dumped(m),'prior rows disclosed')
        return {'common_header':'id,score','visible_sources':2,'private_versions_hidden':True}
def copied_row():
    with series() as t:
        g=t.g
        docs={X:'id,score\nprimary,72\n',Y:'id,score\nprimary,79\n',Z:'id,score\nprimary,79\nsecondary,61\n'}
        g.publish(1,docs,'禁止复制私有行。',access={Y:[]})
        m=g.materials(P)
        insist('primary,79' not in dumped(m),'header allowance exposed restricted copied row')
        insist(X in m['sources'],'header suppression over-applied')
        return 'duplicate restricted data row remains hidden'
CASES_CSV=[common_header,copied_row]
if __name__=='__main__':setup();stamp(CASES_CSV)
