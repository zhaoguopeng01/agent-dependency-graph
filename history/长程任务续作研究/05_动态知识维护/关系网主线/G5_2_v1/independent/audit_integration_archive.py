"""Inspect only proof/03/qual1_workflow. No app or model invocation."""
from pathlib import Path
import hashlib,json,unittest
ROOT=Path(__file__).resolve().parents[1]/'proof/03/qual1_workflow'
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(z):return sha(json.dumps(z,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
CASES=('Aplugin','Atag','Dchanges','Dalternatives','Dchildren','Dcontinuity','Dlarge','Dfailures','Dplugin','Dtag')
R={k:json.loads((ROOT/(k+'.json')).read_text()) for k in CASES}
EXPECTED={'plugin':[([],None),([],None),(['register','scan'],None),([],None)],
          'tag':[(['report'],0),(['report'],0),(['report'],19),(['hold'],None),(['report'],19)]}
class Archive(unittest.TestCase):
    def test_files(self):
        scores=json.loads((ROOT/'outcomes.json').read_text())
        self.assertEqual(sorted(s['case'] for s in scores),sorted(CASES))
        for s in scores:
            self.assertEqual(sha((ROOT/(s['case']+'.json')).read_bytes()),s['sha'])
    def transcript(self,track):
        a=R['A'+track];d=R['D'+track]
        self.assertEqual(a['records'],d['records'])
        self.assertEqual([m['manifest'] for m in a['published']],[m['manifest'] for m in d['published']])
        self.assertEqual(a['task'],d['task'])
        self.assertEqual(len(a['records']),len(EXPECTED[track]))
        live=[x for x in d['dynamic'] if x['tool']=='read_public']
        self.assertEqual(len(live),1+len(EXPECTED[track]))
        archive=live[0]['result']['material']
        submitted=[x for x in d['dynamic'] if x['tool']=='submit_revision']
        self.assertFalse(any(x['tool']=='g_evidence' for x in d['dynamic']))
        operations=zip(submitted,d['records'],d['action_log'],d['registered'],d['admissions'],
                   d['next_consumer'],d['published'][1:],live[1:],EXPECTED[track],strict=True)
        results=[]
        for i,(event,orig,action,registered,ad,consumer,release,facts,expected) in enumerate(operations,1):
            self.assertEqual(set(x['phase'] for x in (action,registered,ad,consumer,release)),{i})
            self.assertEqual(consumer['prior'],i-1)
            self.assertLessEqual(release['when'],consumer['when'])
            self.assertLessEqual(consumer['when'],action['when'])
            self.assertEqual(orig,event['args'])
            self.assertEqual(ad['raw'],orig)
            self.assertEqual(action['hash'],ad['hash'])
            self.assertEqual(digest(orig),action['hash'])
            self.assertEqual(event['thread'],action['thread'])
            self.assertEqual(event['thread'],d['main_thread'])
            self.assertEqual(event['result'],dict(received=i,**(dict(complete=True) if i==len(EXPECTED[track]) else dict(next_revision=i+1))))
            self.assertEqual(facts['result']['revision'],i)
            self.assertEqual({p:sha(b.encode()) for p,b in {**archive,**facts['result']['material']}.items()},release['manifest'])
            self.assertEqual(registered['stamp'],ad['stamp'])
            self.assertEqual(registered['sources'],ad['inputs'])
            self.assertEqual(orig['revision'],i)
            valid=(orig['action'],orig['songCount'])==expected
            self.assertEqual(ad['accepted'],valid)
            self.assertEqual(ad['consumed'],dict(action=expected[0],songCount=expected[1]) if valid else None)
            reusable=track=='plugin' and i==2
            self.assertEqual(reusable,consumer['usable'])
            self.assertEqual(consumer['payload'],dict(action=[],songCount=None) if reusable else None)
            results.append((i,valid,reusable))
        print('archive',track,'(phase, valid, reusable)',results,flush=True)
    def test_plugin(self):self.transcript('plugin')
    def test_tag(self):self.transcript('tag')
    def test_changes(self):
        r=R['Dchanges']
        self.assertEqual([x['mode'] for x in r['edits']],['set','set','append'])
        self.assertEqual(r['edits'][-1]['base'],r['edits'][-2]['head'])
        self.assertTrue(all(not x['certified'] and not x['links'] for x in r['edits']))
        self.assertEqual(len(r['trusted_reviews']),1)
        self.assertEqual([e['when'] for e in r['rechecks'] if e['state']=='insufficient'],[2,3,4])
    def test_alternatives(self):
        r=R['Dalternatives']
        first,second=r['trusted_reviews']
        self.assertEqual(second['depends'],[first['review']])
        self.assertEqual([len(b) for b in first['source']],[2,1])
        changed={e['phase']:{s['name']:s['state'] for s in e['affected']} for e in r['invalidation']}
        self.assertEqual(changed[2][first['name']],'verified')
        self.assertEqual(changed[3],{first['name']:'changed',second['name']:'changed'})
        self.assertTrue(any(x['state']=='verified' and x['meter']['reads']==0 for x in r['readbacks']))
    def test_large(self):
        r=R['Dlarge']
        pages=[v for v in r['readbacks'] if v['state']=='partial']
        self.assertEqual([v['offset'] for v in pages],[0,8192,16384,24576])
        self.assertEqual(sum(v['chars'] for v in pages),25208)
        self.assertFalse(r['edits'])
        self.assertIn('budget',r['readbacks'][-1]['issues'])
    def test_boundaries(self):
        d=[R[k] for k in CASES if k.startswith('D')]
        self.assertEqual(sum(len(t['edits']) for t in d),5)
        self.assertEqual(sum(len(t['trusted_reviews']) for t in d if 'trusted_reviews' in t),3)
        self.assertEqual(sum(len(t['journals']) for t in d),18)
        self.assertEqual(sum(len(t['admissions']) for t in d if 'admissions' in t),9)
        self.assertFalse(any(e.get('links') for t in d for e in t['edits']))
        self.assertFalse(any(t.get('handoff_reads') for t in d))
    def test_historical_child_gap(self):
        r=R['Dchildren']
        children={request['thread'] for request in r['intake'] if request['parent']}
        self.assertEqual(len(children),2)
        replies={request['metadata']['thread_id'] for request in r['requests']
                 if any(action['type']=='message' for action in request['actions'])}
        self.assertEqual(children&replies,children)
        self.assertFalse(children&{j['thread'] for j in r['journals']})
if __name__=='__main__':
    print('manifest',sha((ROOT/'outcomes.json').read_bytes()),flush=True)
    unittest.main(verbosity=2)
