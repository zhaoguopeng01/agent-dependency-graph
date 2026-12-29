"""Offline refusal, authorization and paired process reinspection. No client."""
import unittest,sys,json,copy
from pathlib import Path
from types import SimpleNamespace as Obj
sys.path.insert(0,str(Path(__file__).resolve().parent))
import drive as run, client as x
from host import call,digest
from client import prior,H,R,get,sha
def mock(a):return get(R/f'offline/test{a}1/{a}.json')
base=Path('/private/tmp/g52_fake/isolated/ch/memories')
def checked(path='MEMORY.md',name='read',d=False,other=[]):
    l=Obj(d=d,b=Obj(home=base.parent))
    items=[call(name,dict(path=path),'memories'),*other]
    pre=digest(items)
    row={}
    obj={'tools':[dict(type='namespace',name='memories',tools=[dict(name=t) for t in ('read','search','list','add_ad_hoc_note')])]}
    x.safe_operations(l,items,obj,row)
    assert digest(items)==pre
    return row
class Bound(unittest.TestCase):
    def test_scoped(self):
        for nm in ('read','search','list'):
            self.assertIn('expect_native_rejection',checked(str(base/'MEMORY.md'),nm))
            self.assertNotIn('expect_native_rejection',checked('MEMORY.md',nm))
            self.assertRaises(RuntimeError,checked,str(base),nm,True)
    def test_outside(self):
        for nm in (str(base)+'-other/',str(base)+'/../config.toml','/private/tmp/g52_other/isolated/ch/memories/MEMORY.md',str(base)+'//MEMORY.md',str(base)+'/\x00','/tmp/x','../config.toml','~'):
            self.assertRaises(RuntimeError,checked,nm)
    def test_prohibited(self):
        for f in ('add_ad_hoc_note','write','delete'):
            self.assertRaises(RuntimeError,checked,str(base),f)
        self.assertRaises(RuntimeError,checked,str(base),'search',False,[call('add_ad_hoc_note',{},'memories')])
    def test_batch(self):
        self.assertRaises(RuntimeError,checked,str(base),'read',False,[call('list',{},'memories') for i in range(16)])
    def test_prefix(self):
        run.check_previous()
        s=run.accumulated([run.OLD3])
        self.assertEqual(s['total'],73697550)
        self.assertEqual({k:21-s['counts'][k] for k in 'AD'},{'A':20,'D':21})
        self.assertRaises(AssertionError,run.accumulated,[run.OLD3]*2)
    def test_spent(self):
        for k in 'AD':
            s=run.accumulated([run.OLD3]);s['counts'][k]=20
            limit=prior.BALANCE-s['spent'][k]
            run.fence(k,s,limit)
            self.assertRaises(RuntimeError,run.fence,k,s,limit+1)
            s['counts'][k]=21
            self.assertRaises(RuntimeError,run.fence,k,s,1)
            run.fence('D' if k=='A' else 'A',s,1)
    def test_unresolved(self):
        s=run.accumulated([run.OLD3]);s['unknown']=1
        self.assertRaises(RuntimeError,run.fence,'D',s,1)
    def test_restart(self):
        r=get(run.P/'A.json')
        self.assertTrue(run.previous_eligible(r))
        for v in (dict(stopped=None),dict(records=[{}]),dict(action_log=[{}]),dict(cleanup=False),dict(submitted_all=True),dict(dynamic=[dict(tool='submit_revision')])):
            self.assertFalse(run.previous_eligible(dict(r,**v)))
    def test_clients(self):
        aa,dd=mock('A'),mock('D')
        self.assertEqual(prior.score_facts_from(aa),prior.score_facts_from(dd))
        self.assertEqual(len(aa['published']),6)
        self.assertEqual(aa['reader']['profile'],dd['reader']['profile'])
        self.assertEqual(aa['requests'][aa['main_from']]['common_hash'],dd['requests'][dd['main_from']]['common_hash'])
        probe=prior.initial()['report']
        for a,r in zip('AD',[aa,dd]):
            pre=R/f'offline/test{a}1'
            q=get(pre/'receipt.json')
            self.assertTrue(q['simulated'] and r['cleanup'] and r['submitted_all'])
            self.assertEqual(q['source'],sha(pre/(a+'.json')))
            self.assertEqual(q['ledger'],sha(pre/'budget.jsonl'))
            self.assertEqual(sha(R/'client.py'),get(pre/'start.json')['client'])
            self.assertEqual(sha(R/'drive.py'),get(pre/'start.json')['script'])
            self.assertEqual(x.verify(r),q['readers'])
            self.assertEqual(r['records'],get(H/'proof/04/pair02/A.json')['records'])
            self.assertEqual([q['readers'][t] for t in ('approved','denied','started')],[1,1,1])
            rows=r['requests'][r['main_from']:]
            self.assertEqual(len(rows),18)
            self.assertTrue(all(m['live_eligible_tools']==probe[a]['tools'] for m in rows))
            self.assertTrue(all(t['request']['nonmemory_tool_hash']==probe[a]['nonmemory'] for t in rows))
            self.assertEqual(r['supplement']['running_channel'],'native' if a=='A' else 'LinkedChannel')
        self.assertEqual([z['reusable'] for z in dd['handoff_reads']],[True,False,False,False])
    def test_memory(self):
        r=mock('A');seen=x.classify(r)
        self.assertEqual([v['kind'] for v in seen],['invalid_absolute','lookup','invalid_absolute','invalid_absolute','lookup','lookup','missing_or_not_file'])
        calls=r['requests'][r['main_from']:]
        self.assertEqual(x.normal(calls[0]['visible_output']['calls'][0]['arguments']).replace(' ',''),
           x.normal(get(run.P/'A.json')['requests'][-1]['visible_output']['calls'][0]['arguments']).replace(' ',''))
        self.assertIn('archive/operations.md',calls[2]['first_receipts'][0]['output'])
        self.assertEqual(x.verify(r)['native_refused'],4)
    def test_receipt_link(self):
        for fail in ('id','result','metadata','stderr','logged'):
            r=mock('A')
            row=r['requests'][r['main_from']+1]
            if fail=='id':row['forward']['tool_ids']=[]
            if fail=='result':row['first_receipts'][0]['output']='forged'
            if fail=='metadata':row['metadata']['turn_id']='elsewhere'
            if fail=='stderr':r['exits'][-1]['native_error_hashes'].pop()
            if fail=='logged':r['memory_native_receipts'][0]['kind']='lookup'
            self.assertRaises(AssertionError,x.verify,r)
if __name__=='__main__':
    assert __debug__
    unittest.main()

