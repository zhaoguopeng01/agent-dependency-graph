"""Descriptive replay CPU time, separate from the seven-project cost comparison."""
from text51 import *
from replay5 import lapse,clock
from statistics import median
import archive_edits
def run():
    rows=[]
    for i in range(6):
        rec={}
        for meth in (['G5','G5.1'] if not i%2 else ['G5.1','G5']):
            st=clock()
            if meth=='G5':data=[archive_edits.replay(k) for k in CONF]
            else:data=[extract(k) for k in CONF]
            rec[meth]=lapse(st)
        rows.append(rec)
    return dict(time=rows,median_cpu={k:median(z[k][0] for z in rows) for k in rows[0]})
if __name__=='__main__':
    r=run();print(r['median_cpu']);save('trail_cost.json',r)
