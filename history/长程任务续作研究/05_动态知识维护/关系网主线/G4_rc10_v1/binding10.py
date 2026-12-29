"""Public boundary for frozen read projections. A plan ID is not a page ID."""
from base10 import *
from segments10 import Segments
from route10 import Router
import re

def verify_visible(z,g):
    require(set(z.db)==set(g.bank.docs)|set(g.bank.alias)|set(z.new),'archive gap')
    require(all(d['id']==k for k,d in z.db.items()),'id drift')
    require(all(re.fullmatch(r'T[1-9]\d*',k) and int(k[1:])<z.t for k in z.history),'history from future')
    require(z.epoch==z.day+'T23:59:59.999Z','clock drift')
    require(set(z.new)==z.now and z.old==z.db.keys()-z.now,'arrival drift')
    require(fp(dict(archive=list(z.db.values()),new=z.new,previous=z.history,day=z.day,task=z.words))==z.visible,
            'snapshot drift')
    for i in g.bank.alias:
        doc=g.bank.docs[g.bank.alias[i]];new=z.db[i]
        require((new['title'],new['body'])==(doc['title'],doc['body']),'alias drift')

class CheckedRouter(Router):
    def plan(self,z,g,cap=OPEN):
        verify_visible(z,g)
        return super().plan(z,g,cap)

class BoundSegments(Segments):
    def page_id(self,page):
        require(type(page) is int and 1<=page<=len(self.views),'page')
        return fp([self.stamp,self.parts,page,self.views[page-1]])
    def read_page(self,page,ticket,ids=(),keys=(),limit=OPEN):
        require(ticket==self.page_id(page),'different view')
        return self.expand(self.stamp,ids,keys,limit)
