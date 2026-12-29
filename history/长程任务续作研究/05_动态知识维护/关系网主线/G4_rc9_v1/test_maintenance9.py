import unittest
from lifecycle9 import *
from retrieval_s import Desk

class Budget:
    def __init__(self,left=TOTAL,answers=()):
        self.left=left;self.queue=list(answers);self.count=0
    def query(self,role,prompt,schema,vis):
        self.count+=1
        self.left-=tokens(prompt)+1500
        return self.queue.pop(0)

class Intake(unittest.TestCase):
    def test_reserve(self):
        b=Budget(left=52000)
        self.assertEqual(maintenance({'tasks':['data']},b),({'changes':[]},'',True))
        self.assertEqual(b.count,0)
        self.assertEqual(maintenance({'tasks':[]},b),({'changes':[]},'',False))
    def test_never_salvage_failed_page(self):
        b=Budget(answers=[({'changes':[dict(key='a')],'more':True},''),(None,'over_output')])
        self.assertEqual(maintenance({'tasks':['data'],'sources':{}},b),({'changes':[]},'over_output',True))
        self.assertEqual(b.count,2)
    def test_duplication(self):
        b=Budget(answers=[({'changes':[dict(key='a')],'more':True},'')]*2)
        self.assertEqual(maintenance({'tasks':['p'],'sources':{}},b)[1],'duplicate_key')
    def test_recheck(self):
        for t in (3,4,5):
            g,_=historical(t);z,_,_=desk(t)
            raw,access=accepted(t)
            up,rec=ingest(g,z,raw,access)
            found=[x for x in rec['checks'] if x['read']]
            self.assertEqual(len(found),1)
            x,=found
            for sid,ns in x['missing'].items():
                self.assertEqual(x['verified'][sid][-1],[[n,z.db[sid]['body'].splitlines()[n-1]] for n in ns])
            self.assertEqual(g.table[x['key']]['state'],'pending' if t==5 else 'valid')
            if t==4:self.assertEqual(g.table['AT2024hgl/外部候选查图']['state'],'pending')
            if t==5:self.assertEqual(g.pending[x['key']],'review changed proof')
    def test_wrong_version_and_bad_line(self):
        g,_=historical(3);z,_,_=desk(3)
        raw,access=accepted(3); k='DECam/首夜观测'
        z.db['36245']['body']+=' edited'
        rows,_,rec=hydrate(z,g,raw,access)
        self.assertEqual(rows[k]['state'],'pending')
        self.assertFalse(any(x['read'] for x in rec['checks']))
        z=desk(3)[0]
        rows,_,rec=hydrate(z,g,raw,access,cap=1)
        self.assertEqual(rows[k]['state'],'pending')
    def test_incomplete_does_not_authorize(self):
        g,_=historical(3);z,_,_=desk(3)
        raw,access=accepted(3)
        k='DECam/首夜观测'
        copy=deepcopy(next(r for r in raw['changes'] if r['key']==k))
        copy['key']='different'
        raw['changes'].append(copy)
        rows,_,_=hydrate(z,g,raw,access)
        self.assertEqual(rows['different']['state'],'pending')
    def test_fragment(self):
        k='AT2024hfr/JD2460426.590-Swope-i'
        r=read(stage(4)/'G/state.json')['table'][k]
        decision=dict(quote=r['text'].split('。')[1]+'。',key='interpretation',requires=[k],scope=r['scope'],use='review')
        parts,edges=fragment(r,decision)
        self.assertIn('19.69',parts[k]['text'])
        self.assertNotIn('略亮',parts[k]['text'])
        self.assertEqual(edges['interpretation'],[[k]])
        self.assertEqual(parts['interpretation']['state'],'pending')
        for bad in [dict(quote='unreported'),dict(scope='elsewhere'),dict(requires=[])]:
            with self.assertRaises(ValueError):fragment(r,decision|bad)
    def test_trigger_before_model(self):
        doc=lambda i,day,body:dict(id=i,title='Object trace',body=body,utc=day+'T10:00:00Z')
        d1=doc('10001','2024-01-01','initial value'); d2=doc('10002','2024-01-01','secondary work')
        d3=doc('10003','2024-01-02','withdrawal of 10001')
        def row(k,i):return dict(key=k,state='valid',text=k,scope='research',use='store',pins={i:[1]},evidence=[i+':1'],time='2024-01-01')
        g=Graph9()
        g.advance('2024-01-01T23:00:00Z',[d1,d2],{'A':row('A','10001'),'B':row('B','10002'),'C':row('C','10002'),'D':row('D','10002')},{'B':[['A']],'C':[['B']]})
        z=Desk(2,[d1,d2,d3],['10003'],'2024-01-02',{},'Inspect previous work')
        self.assertEqual(plan(z,g)['keys'],['A','B','C'])
        self.assertEqual(plan(z,g,False)['keys'],['A'])
        z0=Desk(2,[d1,d2],[],'2024-01-02',{},'Inspect previous work')
        self.assertFalse(plan(z0,g)['tasks'])
    def test_under_limit(self):
        for t in range(1,7):
            z,a,_=desk(t);g,_=historical(t)
            p=plan(a,g)
            self.assertLessEqual(tokens(a.render(p['sources'])),OPEN)
            self.assertFalse(set(p['sources'])-z.db.keys())
            self.assertFalse(set(p['keys'])-g.table.keys())
            prior={c['key'] for c in accepted(t)[0]['changes']} & g.table.keys()
            self.assertFalse(prior-set(p['keys']))
