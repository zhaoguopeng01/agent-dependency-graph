"""Blind diagnostic for the ten already known additional reviews."""
from checklayout11 import *
def build():
    out={}
    for t in (2,6):
        old=read(P10/'joint_result.json')[str(t)]
        n,z=fixture(t)
        entries={};ids=set()
        for c in sum(answers(t),[]):
            if c['key'] not in old['extra_wait']:continue
            a,b=anchors(c['evidence'],z);require(not b,'anchor')
            ids.update(a)
            entries[fp(c)[:8]]=c
        out[str(t)]=dict(date=z.day,claims=dict(sorted(entries.items())),text=z.render(dict.fromkeys(sorted(ids))))
    return out
if __name__=='__main__':write(ROOT/'pincheck.json',build())
