import unittest
from tempfile import TemporaryDirectory
from revision9 import *
from test_graph9 import doc,row

class Revision(unittest.TestCase):
    def test_scope_time(self):
        g=GuardedGraph9()
        with self.assertRaises(ValueError):g.advance('01',[doc('d')],{'a':row('a',time='02')},{})
        g.advance('01',[doc('d')],{'a':row('a',until='03',purposes=['private'])},{})
        g.advance('02',[],{'a':row('a')},{})
        self.assertEqual(g.resolve('a','public')['state'],'pending')
        with self.assertRaises(ValueError):g.advance('02',[],{'a':row('a',purposes=['public'])},{})
        g.advance('03',[],{'a':row('a')},{})
        self.assertEqual(g.resolve('a','private')['state'],'revoked')
    def test_claim_tamper(self):
        decisions=read(HERE/'rulings.json')['3']
        z=desk(3)[0];g,d=historical(3)
        raw,v=accepted(3)
        k=decisions[0]['key']
        c=next(r for r in raw['changes'] if r['key']==k)
        c.update(scope='全时段',text='已检出对应体',use='停止所有观测')
        before=fp(g.snapshot())
        with self.assertRaises(ValueError):intake(z,g,raw,v,decisions)
        self.assertEqual(before,fp(g.snapshot()))
        intake(z,g,raw,v)
        self.assertEqual(g.resolve(k,'public')['state'],'pending')
        self.assertEqual(g.resolve(k,'public')['use'],'')
    def test_original_position_review(self):
        for t in [3,4,5]:
            g,_=historical(t);z=desk(t)[0]
            rulings=read(HERE/'rulings.json')[str(t)]
            intake(z,g,*accepted(t),rulings)
            self.assertEqual(g.table[rulings[0]['key']]['state'],'pending' if t==5 else 'valid')
            if t==4:self.assertEqual(g.table['AT2024hgl/外部候选查图']['state'],'pending')
    def test_partial_no_certificate(self):
        for t in [3,4,5]:
            g,_=historical(t);z=desk(t)[0];raw,v=accepted(t)
            x=intake(z,g,raw,v)
            self.assertTrue(all(g.table[k]['state']=='pending' for k in x['unverified']))
            j=queue(z,g,raw,v,0)
            self.assertFalse(any(q['read'] for q in j['units']))
    def test_table_bound(self):
        z=desk(2)[0];x=read(HERE/'sol/T2/opening.json')['materials']
        y=whole_tables(z,x,x['tokens'])
        self.assertEqual(x['packet'],y['packet'])
        self.assertTrue(y['partial_tables'])
        y=whole_tables(z,x)
        self.assertTrue(set(range(13,21))<=set(y['shown']['36273']))
        self.assertLessEqual(y['tokens'],OPEN)
    def test_legacy_use(self):
        for t in (2,6):
            z=desk(t)[0];g,d=historical(t)
            flow=Pipeline(GuardedGraph9.restore(g.snapshot()),d)
            p=flow.prepare(z);ex=read(HERE/f'sol/T{t}/extract.json')
            self.assertEqual(p,read(HERE/f'sol/T{t}/plan.json'))
            info,v=flow.apply(z,ex['changes'],p,ex['partial'])
            self.assertEqual(set(v['old_use_review']),{'Mag075741/首夜i','Mag080604/首夜i','Magellan/首夜初查'})
            self.assertIn('36272',v['packet'])
            self.assertNotIn('先用独立曝光或更深复拍验证低显著性信号',v['packet'])
            self.assertEqual(flow.g.table['Mag080604/首夜i']['state'],'valid')
            self.assertLessEqual(v['tokens'],OPEN)
            if t==2:self.assertTrue(set(range(13,21))<=set(v['shown']['36273']))
            else:
                self.assertIn('T4/record.md#7',v['history'])
                self.assertTrue(set([12,13,14,15])<=set(v['shown']['36328']))
                self.assertEqual(flow.g.table['AT2024hfr/JD2460426.590-Swope-i']['state'],'revoked')
    def test_delivery_and_commit(self):
        class Sim:
            def __init__(self):
                self.left=TOTAL;self.logs=[]
            def can(self,p):return self.left>tokens(p)+ONE
            def query(self,role,prompt,sch,vis):
                self.logs.append(role);self.left-=tokens(prompt)+100
                if role=='extract':return dict(changes=[],more=False),''
                if len(self.logs)==2:return dict(ops=['ASK 当前核查'],edits=[],submit=False),''
                return dict(edits=[dict(file='record.md',mode='set',text='test-only',before='')],ops=[],submit=True),''
        with TemporaryDirectory() as td:
            b=Sim();flow=Pipeline()
            y=flow.run(desk(1)[0],b,Path(td)/'files')
            self.assertTrue(y['delivered']);self.assertIn('T1',flow.d.files)
            self.assertEqual(b.logs,['extract','write','write'])
            self.assertIn('pending',y['result']['log'][0]['page'])
if __name__=='__main__':unittest.main()
