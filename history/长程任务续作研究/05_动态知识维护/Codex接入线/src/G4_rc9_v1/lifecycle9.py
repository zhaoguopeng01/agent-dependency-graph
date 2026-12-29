"""Integration boundary. Prior inputs stop before the task cut. No label imports."""
from maintain9 import *
from graph9 import Graph9
from query9 import Delivery9
import json
def ingest(g,z,raw,view):
    rows,edges,rec=hydrate(z,g,raw,view)
    updates=g.advance(z.epoch,[z.db[i] for i in z.new],rows,edges)
    return updates,rec
def handoff(d,z,g,p,update,unfinished):
    changed=set(update['changed'])
    note='自动维护有未完成项，请核对本期原件。\n' if unfinished else ''
    gaps=[*p['omitted'],*p['partial']]
    if gaps:note+='维护未读全的材料编号 '+fmt(gaps)+'。查档不受此限制。\n'
    pack0=d.query(z,g.table,g.rules,changed,z.words,limit=OPEN-tokens(note)-3,resolve=g.resolve)
    pack0['packet']=note+pack0['packet']
    pack0['tokens']=tokens(pack0['packet'])
    require(pack0['tokens']<=OPEN,'opening over budget')
    return pack0
