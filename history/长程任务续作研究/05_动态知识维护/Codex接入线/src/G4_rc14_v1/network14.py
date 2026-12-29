"""Versioned local network with one authoritative operational graph."""
from local14 import *
from guard14 import Graph14,Reader14
from network13 import Network13,ScopeGraph
from files14 import Files14
from workflow14 import Work14
class Network14(Work14,Files14,Network13):
    def __init__(self,g=None,d=None):
        super().__init__(None if type(g) is Graph14 else g,d)
        self.g=g if type(g) is Graph14 else Graph14.restore(self.g.snapshot())
        self.reader=Reader14(self.g,self.d)
        self._reset_files()
    def checkpoint(self):
        data=dict(version='G4-rc14',base=super().checkpoint(),files=self._file_checkpoint())
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,checkpoint):
        data=checkpoint['data']
        require(fp(data)==checkpoint['sha'] and data['version']=='G4-rc14','version mismatch')
        n=super().restore(data['base'])
        n.g=Graph14.restore(n.g.snapshot())
        n.reader=Reader14(n.g,n.d)
        n._restore_files(data['files'])
        return n
