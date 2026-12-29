"""Offline tests only. The index never reads marks or calls a model."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

from edges10 import EvidenceIndex, AdaptiveEvidenceIndex, bound_receipt, digest

HERE=Path(__file__).resolve().parent
RC6=HERE.parent/'G4_rc6_v1'
RC7=HERE.parent/'G4_rc7_v1'
LOCK='7c17a08de5cc9bed6bf7ce3daf68b25d57a15dbaedaae35b0492904f5e3707a7'
FIRST_HASH='a87182f28d066a87a35a052412a608a61b1a8ed2fc0588f13e2ba97cd881de1d'

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def sem(a='A',b='C'):
    return dict(src=a,dst=b,kind='支撑',basis='须先取得凭证')

class Directions(unittest.TestCase):
    def setUp(self):
        self.g=EvidenceIndex()
        self.nodes=[('A','实验记录'),('B','日期凭证')]
    def turn(self,t):
        return self.g.update('r',self.nodes+[('C',t)])['edges']
    def test_and_or(self):
        for s,mode in [('A和B推出C','all'),('依据【A】与【B】执行','all'),('根据A或B执行','any'),
                       ('based on A and B','all'),('依据A、B执行','unknown')]:
            r=self.turn(s)
            self.assertEqual([(e['src'],e['dst']) for e in r],[('A','C'),('B','C')])
            self.assertTrue(all(e['group'][0]['mode']==mode and not e['can_authorize'] for e in r))
            self.assertEqual(self.g.affected('r',['B']),[] if mode=='unknown' else ['C'])
    def test_scope(self):
        self.nodes=[('A','旧版记录'),('B','本期实验')]
        a,b=self.turn('本期依据A和B执行')
        self.assertEqual(a['tier'],'review')
        self.assertIn('scope',a['barrier'])
        self.assertEqual(b['tier'],'priority')
    def test_negation_and_uncertainty(self):
        self.assertEqual([e['tier'] for e in self.turn('不依据A；依据B执行')],['context','priority'])
        for s,reason in [('不依赖A；依赖A','conflict'),('若依据A执行','conditional'),('依据A、B执行','group')]:
            self.assertIn(reason,self.turn(s)[0]['barrier'])
            self.assertEqual(self.g.affected('r',['A']),[])
            self.assertEqual(self.g.affected('r',['A'],True),['C'])
    def test_reverse_and_one_hop(self):
        a=self.g.update('r',[('A','依赖B'),('B','依赖A'),('C','依赖B')])
        self.assertEqual(self.g.affected('r',['A'],True),['B'])
        self.assertEqual(self.g.affected('r',['A']),[])
        self.assertEqual(self.g.affected('r',['B']),['C'])
        self.assertFalse(any(x['can_authorize'] for x in a['edges']))
    def test_stale_and_rollback(self):
        count=[]
        def extract(rows):
            count.append(1)
            return [sem()] if rows[0][1]=='实验记录' else []
        vals=self.nodes+[('C','交接记录')]
        version=self.g.update('r',vals,extract)
        version['edges'][0]['tier']='priority'
        cached=self.g.update('r',vals,extract)
        self.assertTrue(cached['cache_hit'])
        self.assertFalse(cached['recomputed_frames'])
        self.assertEqual(cached['edges'][0]['tier'],'review')
        new=self.g.update('r',[('A','已撤销')]+vals[1:],extract)
        self.assertEqual(new['changed'],['A'])
        self.assertEqual(new['recomputed_frames'],1)
        self.assertEqual(new['retired'],[('A','C')])
        self.assertEqual(self.g.review('r',['A']),[])
        rollback=self.g.update('r',vals,extract)
        self.assertEqual(rollback['version'],version['version'])
        self.assertTrue(rollback['cache_hit'])
        self.g.update('r',vals,extract,extractor='v2')
        self.assertEqual(len(count),3)
    def test_receipt(self):
        inp=self.nodes+[('C','当前说明')]
        src=[(k,t,i) for i,(k,t) in enumerate(inp)]
        callback=bound_receipt(src,[sem()])
        self.g.update('r',inp,callback)
        with self.assertRaises(ValueError):
            self.g.update('r',[inp[0],('B','无关新增'),inp[2]],callback)
        self.assertEqual(self.g.affected('r',['A'],True),['C'])
        new=self.g.update('r',inp,bound_receipt(src,[]))
        self.assertEqual(new['retired'],[('A','C')])
        self.assertEqual(self.g.affected('r',['A'],True),[])
    def test_isolation_and_deletion(self):
        self.turn('依据A执行')
        self.g.update('other',self.nodes)
        self.assertFalse(self.g.affected('other',['A'],True))
        self.assertEqual(self.g.affected('r',['A']),['C'])
        self.assertEqual(self.g.update('r',[])['retired'],[('A','C')])
        self.assertFalse(self.g.affected('r',['A'],True))
    def test_bad_input(self):
        for data in [[('X','甲'),('X','乙')],[('A','')],[(None,'甲')]]:
            with self.assertRaises(ValueError):self.g.update('r',data)
        for vals in [[sem('A','A')],[sem('A','B')]*2,[sem()],[{}]]:
            with self.assertRaises(ValueError):self.g.update('r',self.nodes,lambda rows:vals)

class Adaptive(Directions):
    def setUp(self):
        self.g=AdaptiveEvidenceIndex()
        self.nodes=[('A','实验记录'),('B','日期凭证')]
    def check_forms(self,phrases,expected,tier,mode='one'):
        for p in phrases:
            with self.subTest(p=p):
                rows=self.turn(p)
                self.assertEqual([e['src'] for e in rows],list(expected))
                for e in rows:
                    self.assertEqual(e['tier'],tier)
                    self.assertEqual(e['group'][0]['mode'],mode)
                    self.assertFalse(e['can_authorize'])
    def test_joint_forms(self):
        self.check_forms(('C基于[ A ]与【B】','依据A和B执行','A和B推出C','由A及B推导出C','A+B→C','C requires A and B'),'AB','priority','all')
    def test_indirect_forms(self):
        self.check_forms(('A为C提供依据','A是C的前提','A→C','C依赖A','C以A为准','C参考《A》','C supported by A'),'A','priority')
    def test_conditional_forms(self):
        self.check_forms(('假如C依赖A','C若获A批准方能执行','C仅在A满足时执行','C暂定依赖A','C may depend on A'),'A','review')
    def test_negative_forms(self):
        self.check_forms(('C不再依赖A','C无需参考A','不能由A推导出C','C并非根据A','C does not depend on A'),'A','context')
        self.assertEqual([(e['src'],e['tier']) for e in self.turn('C依赖A且不依赖B')],[('A','priority'),('B','context')])
    def test_other_target_or_version(self):
        self.check_forms(('A→B','A依赖B','A的依据是B','C依据A-1','C依据[旧版A]','C基于A2','C依赖A.v1'),'','')
        self.check_forms(('C依赖A或A1','C依赖A或[旧版A]'),'A','review','unknown')
    def test_alternative_forms(self):
        self.check_forms(('C依赖A或B','C基于A或者B','C requires A or B','依据【A】或【B】执行'),'AB','priority','any')
    def test_stale_event(self):
        version=self.g.update('r',self.nodes)['version']
        self.g.update('r',self.nodes+[('C','依据A')])
        with self.assertRaises(ValueError):self.g.event_review('r',version,{})

def predict(index_type=EvidenceIndex):
    if not __debug__:raise RuntimeError('assertions must be enabled')
    assert sha(HERE/'edges10.py')==LOCK
    sources=[HERE/'edges10.py',RC6/'prediction.lock.json',RC6/'relations6.py',RC6/'represent6.py',RC7/'impact7.py']
    docs=read(RC6/'prediction.lock.json')['positions']
    assert docs['wrong3']['analysis']['frames']==docs['wrong2']['analysis']['frames']
    index=index_type()
    data={};pred={};positions={};rule_only=set();alerts={};unassisted={}
    for k in ('9','13','wrong2'):
        a=docs[k]['analysis']
        f=a['frames']
        folder=RC6/'semantic'/k
        request=folder/'use'/'request.json'
        sources.extend([request,folder/'record.json'])
        record=read(folder/'record.json')
        assert record['keys']==[x['key'] for x in f] and not record['invalid']
        assert sha256(request.read_bytes().rstrip()).hexdigest()==record['bill']['request_sha256']
        prompt=json.loads(read(request)['messages'][0]['content'].split('\n')[-1])
        assert [(p['id'],p['text']) for p in prompt]==[(i+1,x['span'][2]) for i,x in enumerate(f)]
        parts=[(x['key'],x['span'][2], i==0 or x['block']!=f[i-1]['block']) for i,x in enumerate(f)]
        bound=bound_receipt([(x['key'],x['span'][2],x['block']) for x in f],record['edges'])
        for i,x in enumerate(f):positions[k,x['key']]=i
        raw_index=index_type()
        no_sem=raw_index.update(k,parts)
        rule_only.update((k,e['src'],e['dst']) for e in no_sem['edges'] if e['tier']!='context')
        result=index.update(k,parts,bound,extractor='rc6.r1')
        if index_type is AdaptiveEvidenceIndex:
            import revise7
            for event in ([k,'wrong3'] if k=='wrong2' else [k]):
                d,_=revise7.prior(int(event) if event.isdigit() else event)
                for view,v,container in [(index,result,alerts),(raw_index,no_sem,unassisted)]:
                    z=view.event_review(k,v['version'],d)
                    assert not any(x['can_authorize'] for x in z['alerts'])
                    container[event]=z
        edges=result['edges']
        assert not any(e['can_authorize'] for e in edges)
        assert {(e['src'],e['dst']) for e in edges if 'rule' in e['reason']}=={(e['src'],e['dst']) for e in a['edges']}
        again=index.update(k,parts,bound,extractor='rc6.r1')
        assert again['cache_hit'] and again['recomputed_frames']==0 and again['edges']==edges
        reordered=index.update(k,parts,bound_receipt([(x['key'],x['span'][2],x['block']) for x in f],record['edges'][::-1]),extractor='rc6.r1')
        assert reordered['edges']==edges
        try:index.update(k,parts+[('new','增补说明')],bound,extractor='rc6.r1')
        except ValueError as error:assert 'source changed' in str(error)
        else:raise AssertionError('stale source')
        for e in edges:
            pred[k,e['src'],e['dst']]=e
        data[k]=dict(frames=len(f),edges=len(edges),version=result['version'],original_tokens=record['bill']['count'],
                     same_hit=again['cache_hit'],changed_rejected=True,permutation_equal=True)
    return (pred,positions,rule_only,data,{str(p.relative_to(HERE.parent)):sha(p) for p in sources},
            digest([[*k,v] for k,v in sorted(pred.items())]),alerts,unassisted)

def report():
    pred,pos,no_sem,docs,sources,ph,_,_=predict()
    assert ph=='6b777651b2b0edcdcd6a1575326b91623fb5f8af9c99fd6a4172c8aea3ac8af0'
    new,_,raw,vd,_,second,alerts,unassisted=predict(AdaptiveEvidenceIndex)
    sources['G4_rc7_v1/revise7.py']=sha(RC7/'revise7.py')
    select=lambda p:{k for k,v in pred.items() if p(v)}
    rule=select(lambda v:'rule' in v['reason'])
    sems=select(lambda v:'semantic' in v['reason'])
    tiers={tier:select(lambda v:v['tier']==tier) for tier in ['priority','review','context']}
    lanes={'rc6_rule':rule,'rc6_semantic':sems,'old_union':rule|sems,'rc10_without_semantic_reviewable':no_sem,
           **tiers,'rc10_reviewable':tiers['priority']|tiers['review'],'all':set(pred)}
    paths=[RC6/'scores.json',RC6/'pair_check/result.json',RC7/'r1.scores.json']
    refs=read(paths[0])['relations']; judged=read(paths[1])['pairs']; use=read(paths[2])['direction']['items']
    key=lambda x: (('wrong2' if str(x['k'])=='wrong3' else str(x['k'])),x['src'],x['dst'])
    gold={key(x) for x in refs if x['certain']}; unclear={key(x) for x in refs if not x['certain']}
    distant={p for p in gold if abs(pos[p[:2]]-pos[p[0],p[2]])>1}
    checked={key(x):x['judged'] for x in judged}
    assert len(checked)==len(judged)==105 and set(checked)==rule|sems
    assert len(gold)==64 and len(unclear)==12
    def stats(keys):
        counts=Counter(checked.get(k,'未判') for k in keys)
        usage=Counter(x['label'] for x in use if key(x) in keys)
        return dict(directions=len(keys),confirmed_ref=len(keys&gold),ambiguous_ref=len(keys&unclear),
                    distant_ref=len(keys&distant),checked={s:counts[s] for s in ['明确','模糊','不成立','未判']},
                    impact={s:usage[s] for s in ['影响','无影响','关系不成立']})
    rows={name:stats(keys) for name,keys in lanes.items()}
    expanded={key for key,v in new.items() if v['tier']!='context'}
    compare={'all':stats(set(new)),'reviewable':stats(expanded),'without_semantic_reviewable':stats(raw),
             'priority':stats({key for key,v in new.items() if v['tier']=='priority'})}
    def events(z):
        flagged={(k,x['src'],x['dst']) for k,v in z.items() for x in v['alerts']}
        def index(x):return str(x['k']),x['src'],x['dst']
        seen={index(x) for x in use}
        assert flagged<=seen
        return dict(n=len(flagged),counts=dict(Counter(x['label'] for x in use if index(x) in flagged)),
                    background_only=[[k,x['src'],x['dst']] for k,v in z.items() for x in v['alerts'] if x['tier']=='context'],
                    old_rc7r1_symmetric_diff=len(flagged^{index(x) for x in use if x['G']}))
    current=dict(with_semantic=events(alerts),without_semantic=events(unassisted))
    secondary=dict(prediction=second,docs=vd,lanes=compare,events=current,event_details=alerts,
                   event_rule_details=unassisted,changed_pairs=sorted(set(new)^set(pred)))
    lines=[dict(doc=k[0],src=k[1],dst=k[2],reasons=sorted(v['reason']),tier=v['tier'],barrier=v['barrier'],
                reference='明确' if k in gold else ('模糊' if k in unclear else '未列'),judged=checked.get(k,'未判'))
           for k,v in sorted(pred.items())]
    return dict(algorithm=LOCK,first_hash=FIRST_HASH,adaptive=secondary,prediction=ph,sources=sources,marks={str(p.relative_to(HERE.parent)):sha(p) for p in paths},
                docs=docs,reference=dict(confirmed=len(gold),ambiguous=len(unclear),distant=len(distant),judged=len(judged),
                                         impact_events=len(use),impact_labels=dict(Counter(x['label'] for x in use))),
                lanes=rows,unrecovered=sorted(gold-set(pred)),details=lines)

if __name__=='__main__':
    if sys.argv[1:]==['--report']:print(json.dumps(report(),ensure_ascii=False,indent=2))
    else:unittest.main()
