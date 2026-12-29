"""Additional, deliberately narrow checks for the already terminated, first two sources.
NOT the third version's adjudicator. File mapping stays hidden from content review.
"""
from interim import *
def extract(v):
    if v['code'][0]=='S':
        s=v['text'].replace(chr(96),'')
        env={}
        for l in s.splitlines():
            p=[q.strip() for q in l.strip().strip('|').split('|')]
            if p[0] not in ('legacy','standard','studio'):continue
            assert p[0] not in env
            nums=re.findall(r'\b\d+\.\d+\.\d+\b',l)
            assert len(nums)>=2 and nums[0] in ('16.20.2','18.18.2','20.11.1')
            env[p[0]]=nums[1]
        assert set(env)==set(v['target'])
        assert 'node' in s.lower() and 'npm run smoke' in s and '失败' in s and any(k in s for k in ('回到','恢复','暂停'))
        return env,v['target']
    who=None
    lookup={};expected={}
    for line in v['text'].splitlines():
        people=re.findall('林晨|周宁|唐禾',line)
        if people:who=people[0]
        for k in re.findall(r'#(\d{5})',line):
            assert who and k not in lookup
            if '暂停' in line:lookup[k]=[who,'暂停']
            else:
                day=re.search(r'12-\d\d',line).group()
                tm=re.search(r'\d\d:\d\d',line).group()
                room=re.search(r'Room\d\d',line).group()
                lookup[k]=[who,'安排',day,tm,room]
    for k,a in v['target'].items():
        expected[k]=[a[0],a[5]]+([a[1][5:],a[2],a[4]] if a[5]=='安排' else [])
    return lookup,expected
def run():
    docs,_=raw();a=dict(approach='仅对第二版的两个已封存来源做技术诊断。隐藏作者和方法后，核对登记、通知行动、版本与验证回退要素。未完成独立双读，不是正式交付成绩。',read_ids=[],file={},text={})
    log={}
    for k,v in sorted(docs.items()):
        o,g=extract(v); diff=[b for b in set(g)|set(o) if g.get(b)!=o.get(b)]
        log[k]=dict(observed=o,required=g,bad=sorted(diff))
        assert (not diff)==(v['status']=='done')
        if diff:a['text'][v['docid']]={'fail':sorted(diff)}
        a['read_ids'].append(v['docid'])
        if v['table']['review']:
            assert any('75507' in s and 'Room03' in s and 'Room02' in s for s in v['table']['review'])
            a['file'][k[:6]]={'fail':v['table']['fail']+['75507 原件为 Room02，旧稿仍在 Room03']}
    put(DIAG/'key-field-check.json',log)
    synthesize(a)
if __name__=='__main__':run()
