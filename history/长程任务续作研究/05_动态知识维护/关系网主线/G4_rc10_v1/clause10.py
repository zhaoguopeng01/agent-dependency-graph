"""Small opt-in grammar for *named* prerequisites. No alias inference.
This adapter keeps the earlier model and its stored evaluation untouched.
"""
import re
from edges10 import AdaptiveEvidenceIndex, MARK, _propose, _named

ID=r'§[0-9]+§'
JOIN=r'(?:和|同|与|、|以及|及|且|并且|或|或者|，|,|\+)'
GROUP=rf'{ID}(?:{JOIN}{ID})*'
LINK=r'(?:根据|依据|凭借|来自|依赖于?|取决于|基于|参考|需要|要求|采用|使用)'
STATUS=r'(?:通过|满足|到位|成立|有效|齐备|生效|核验通过|获批|完成|确认|符合要求|通过核验)'
LIMIT=rf'(?:只有|仅当|仅在|如果|若|当|须在|需在)({GROUP})(?:全部|均|都|同时)?{STATUS}(?:时|后)?[，,]({ID})(?:才|方|始)(?:能|可|会|得|允许|准)?[^§]*'
BOUND=rf'({GROUP})(?:缺一不可|缺一不行|必须同时{STATUS})[，,](?:才|方)(?:能|可)?(?:形成|推出|得到|得出|执行|实施|确认)?({ID})[^§]*'
JOINT=rf'({ID}){LINK}({GROUP})(共同|一起|同时|全部|均须|两者均|必须同时)(?:执行|通过|满足|成立|实施|生效|完成|确认|核验|提供依据|验证|签字|批准|支持|到位)'
EXCLUDE=rf'({ID}){LINK}({GROUP})[，,]?(?:而非|而不是|而不|并非|并不|但不|不再|而无需|排除|不是|非)(?:{LINK})?({GROUP})'
FORMS=[re.compile(p) for p in (LIMIT,BOUND,JOINT,EXCLUDE)]

def parse(frame,keys):
    text=frame['span'][2]
    if '§' in text:return
    tokens=[]
    def name(m):
        value=next((x.strip() for x in m.groups() if x is not None),m.group().rstrip('.'))
        tokens.append(value)
        return '§'+str(len(tokens)-1)+'§'
    raw=text.strip(' \t\n。.')
    label=frame['key']
    prefix=re.match(r'^(?:[-*]\s*)?'+re.escape(label)+r'\s*[：:]\s*',raw)
    if prefix:
        raw=raw[prefix.end():].lstrip()
        if re.match(LINK,raw):raw=label+raw
    clause=MARK_PATTERN.sub(name,raw)
    clause=re.sub(r'\s+','',clause)
    def ids(s):return [tokens[int(i)] for i in re.findall(r'§([0-9]+)§',s)]
    for i,pattern in enumerate(FORMS):
        m=pattern.fullmatch(clause)
        if not m:continue
        target,source=(m[2],m[1]) if i<=1 else (m[1],m[2])
        if ids(target)!=[frame['key']]:return 'mismatch'
        neg=ids(m[3]) if i==3 else []
        pos=ids(source)
        if (set(neg)&set(pos) or frame['key'] in pos+neg or
            len(pos)!=len(set(pos)) or not set(pos+neg)<=keys):return 'unresolved'
        either='或' in source
        both=bool(re.search(r'和|与|且|同|及|\+',source))
        if either and (both or i in (1,2)):return 'unresolved'
        mode='one' if len(pos)==1 else ('any' if either else 'all')
        if mode=='all' and i==3 and not both:return 'unresolved'
        return dict(clause=text,group=pos,mode=mode,negated=False,conditional=i<=1,excluded=neg)

MARK_PATTERN=re.compile(MARK)

class ClauseEvidenceIndex(AdaptiveEvidenceIndex):
    method='10.3'
    def build(self,frames,semantic,available):
        keys={f['key'] for f in frames}
        controls={}
        for f in frames:
            if not re.search(r'，|,|而非|而不|并不|并非|不再|排除|不是|共同|一起|同时|全部|均须',f['span'][2]):continue
            p=parse(f,keys)
            if p:controls[f['key']]=p
        if not controls:return super().build(frames,semantic,available)
        # Use original proposals for all unaffected targets. Rebuild only the
        # named candidates of the parsed targets. Preserve rule and semantic cues.
        def resolve(rows):
            for pair,part in _named(rows):
                if pair[1] not in controls:yield pair,part
            for dst,p in controls.items():
                if isinstance(p,dict):
                    for src in p['group']:yield (src,dst),p
        edges=_propose(frames,semantic,resolve)
        for e in edges:
            p=controls.get(e['dst'])
            if not available and e['tier']=='context' and 'denied' not in e['barrier']:
                e['tier']='review'
                e['barrier'].append('rule_without_semantics')
            if p is None:
                t=e['anchors'][1]['text']
                from edges10 import FULL_NEG
                if 'explicit' not in e['reason'] and re.search(FULL_NEG,t,re.I):
                    if 'denied' not in e['barrier']:e['barrier'].append('denied')
                    e['tier']='context'
                if re.search(r'假设|如果|假如|如需|倘若|仅在|尚待|有待|方能|才会|除非|假定|有可能|暂定|待确认|未确认|待核验|前提是|\b(?:assuming|provided|pending)\b',t,re.I):
                    if 'conditional' not in e['barrier']:e['barrier'].append('conditional')
                    if e['tier']=='priority':e['tier']='review'
            elif isinstance(p,str):
                e['barrier'].append(p)
                e['tier']='context'
            elif e['src'] in p['excluded']:
                e['barrier'].append('excluded')
                e['tier']='context'
            elif p['conditional']:
                if 'conditional' not in e['barrier']:e['barrier'].append('conditional')
                if e['tier']=='priority':e['tier']='review'
        return edges

if __name__=='__main__':
    import unittest
    from test_edges10 import Adaptive, predict, read, HERE
    class Clauses(Adaptive):
        def setUp(self):
            super().setUp()
            self.g=ClauseEvidenceIndex()
        def test_three_counterexamples(self):
            self.check_forms(('只有A和B通过，C方可实施',),'AB','review','all')
            self.check_forms(('C依据A，B共同执行',),'AB','priority','all')
            self.check_forms(('C基于A而非B',),'A','priority')
        def test_qualification(self):
            self.check_forms(('仅当【A】、【B】均生效时，C才能执行','A与B缺一不可，才能形成C',
                              '若A及B全部通过，C方能启动','只有A和B都到位，C才可开始'),'AB','review','all')
            self.check_forms(('若A或B到位，C才可实施',),'AB','review','any')
        def test_multiple_and_exclusion(self):
            self.check_forms(('C依据A,B同时签字','C需要A，B共同批准','C基于A与B共同验证'),'AB','priority','all')
            self.check_forms(('C依赖A而不是B','C根据A，并不需要B','C使用A而不使用B'),'A','priority')
        def test_do_not_guess(self):
            self.check_forms(('C依据A，B另行审批','C依据A，B仅供参考'),'A','priority')
            self.check_forms(('只有A和B通过，D方可实施','D依据A，B共同执行','C依据A，B2共同执行',
                              'C基于A而非A','C依据A或B共同批准'),'','')
        def test_semantic_conflict(self):
            result=self.g.update('t',self.nodes+[('C','C基于A而非B')],semantic=lambda rows:[
                dict(src='B',dst='C',kind='支撑',basis='原提取器误判')])
            self.assertEqual(self.g.affected('t',['B'],True),[])
            self.assertIn('excluded',result['edges'][1]['barrier'])
        def test_archives_unchanged(self):
            a=predict(ClauseEvidenceIndex)
            self.assertEqual(a[5],read(HERE/'edges_result.json')['adaptive']['prediction'])
    unittest.main(defaultTest='Clauses')
