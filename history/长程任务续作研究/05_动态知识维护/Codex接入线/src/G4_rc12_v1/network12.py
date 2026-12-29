"""Combined candidate entry. Use query()/g.resolve() for action and inspect_fact()
for a factual reading. Trial callers must keep raw tables internal to maintenance."""
from local12 import require,fp,fmt
from text12 import Text12
from plan12 import Layout12Mixin
from gate12 import UseGraph
from lookup10 import Evidence10,_ranges
from network11 import verify_material
from guard10 import Guard10

class Evidence12(Evidence10):
    def _proof(self,z,k,purpose,scopes,checked):
        path,err=super()._proof(z,k,purpose,scopes,checked)
        if not path:return path,err
        item,cited,hit=path
        if item['state']!='valid':return path,err
        answer=self.g.resolve(k,purpose)
        require(answer['can_authorize'],'missing use adjudication')
        item['use']=answer['use']
        item['receipts']=answer['receipts']
        for a,provided in answer['use_lines'].items():
            for sid,ns in provided.items():
                self._check(z,sid,self._seen[sid])
                lines=sorted(set(cited[a].get(sid,[]))|set(ns))
                cited[a][sid]=lines
                item['evidence'][a][sid]=_ranges(lines)
        return (item,cited,hit),''
class Network12(Layout12Mixin,Text12):
    def __init__(self,g=None,d=None):
        if g is None:g=UseGraph()
        if type(g) is Guard10:g=UseGraph.migrate(g)
        require(type(g) is UseGraph,'unexpected graph implementation')
        super().__init__(g,d)
        self.reader=Evidence12(self.g,self.d)
    def query(self,z,keys,purpose,limit=4096,scopes=None):
        self._verified=verify_material(z,getattr(self,'_verified',None))
        require(z.index=='\n'.join('['+k+'] '+z.db[k]['utc'][:16]+' '+z.db[k]['title'] for k in z.new),'directory drift')
        return super().query(z,keys,purpose,limit,scopes)
    def screen_draft(self,name,*,budget=5,graph_only=True):
        from reverse12 import screen
        d=self.drafts[name]
        return screen(d['parts'],d['edges'],budget=budget,graph_only=graph_only)
    def checkpoint(self):
        data=dict(version='G4-rc12',base=super().checkpoint())
        return dict(data=data,sha=fp(data))
    @classmethod
    def restore(cls,checkpoint):
        data=checkpoint['data']
        require(data['version']=='G4-rc12' and checkpoint['sha']==fp(data),'checkpoint drift')
        n=super().restore(data['base'])
        # Legacy graph10 restores the factual base only. Rebind the exact
        # journal and point reader after reconstructing document projections.
        embedded=data['base']['data']['base']['base']['graph']
        n.g=UseGraph.restore(embedded)
        n.reader=Evidence12(n.g,n.d)
        return n
