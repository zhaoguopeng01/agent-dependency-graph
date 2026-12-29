"""Post-run integrity probes. Altered copies stay in memory and are never passed to a model."""
from check import *
from collections import defaultdict
import re

def run_post():
    data=snapshots();ix=Index.from_verified(data)
    r=g.read(HOME/'result.json')
    prompt=g.read(HOME/'maintain/request.json')['messages'][0]['content']
    p=payload(prompt);have=visible(p)
    assert len(have)==len(ix.visible(have))
    real=r['first_selection']
    def replace(new):
        test=copy.deepcopy(real)
        item,=[x for x in test['items'] if x['key']=='02']
        i,=[i for i,val in enumerate(item['evidence'])if val==['3F24']]
        item['evidence'][i]=[new]
        return test
    cases={}
    alternate,info=match(ix,replace('2F05'),prompt)
    # 2D05a was independently prefetched for this snapshot. Identity cannot use 3D05a here.
    assert len(info['edits'])==1 and info['edits'][0]['resolved']=='2D05a'
    assert ix.lookup('2F05',ix.visible([d for d in have if d['id']!='2D05a'])) is None
    for label,wrong in [('unknown','3F99'),('unseen_part','3F33'),('same_text_earlier_snapshot','2F01')]:
        test=replace(wrong)
        if label=='same_text_earlier_snapshot':
            db={d['id']:d for d in r['state']['archive']}
            assert db['2F01']['text']==db['3F01']['text'] and db['3D01a']in have and db['2F01']not in have and db['2D01a']not in have
        out,audit=ix.resolve(test,have)
        assert not audit['may_compile'] and audit['held_keys']==['02'] and len(audit['intact_keys'])==10
        assert out==test
        try:match(ix,test,prompt)
        except ValueError as exc:assert 'unresolved' in str(exc)
        else:raise AssertionError('invalid test reached compiler')
        cases[label]=dict(held=audit['held_keys'],intact=audit['intact_keys'],blocked=audit['blocks'])
    # Same maintenance response, remove the actual evidence, retain the catalog.
    no_doc=copy.deepcopy(p);no_doc['新增']=[d for d in p['新增'] if d['id']!='3D24a']
    assert any(d[0]=='3F24' for d in no_doc['原有目录'])
    try:match(ix,real,g.fmt(no_doc))
    except ValueError as exc:assert 'unresolved' in str(exc)
    else:raise AssertionError('catalog was counted as visible')
    joint={}
    for j,b,_,_ in data:
        spans=defaultdict(set);docs=defaultdict(list)
        for d in b['docs']:
            fid=b['meta'][d['id']]['src'];docs[fid].append(d)
            for start,end in re.findall(r'^L([0-9]+)-([0-9]+)$',d['text'],re.M):
                spans[fid].update(range(int(start),int(end)+1))
        for f in b['raw']:
            fid=f['id']
            if len(docs[fid])>1 and spans[fid]==set(range(1,len(f['text'].splitlines())+1)):
                actual=ix.lookup(fid,ix.visible(docs[fid]))
                assert actual is None
                joint[fid]=[d['id']for d in docs[fid]]
    return dict(design='unbilled post-hoc in-memory probes',tested_on_real_choice=cases,
        positive_due_to_actual_prefetch=info['edits'],catalog_only_blocked=True,complete_line_union_not_enabled=joint)
if __name__=='__main__':
    assert __debug__
    out=run_post()
    t.stable(R/'audit/postcheck.json',out,'--build' in sys.argv)
    print('No additional calls',list(out['tested_on_real_choice']),list(out['complete_line_union_not_enabled']))
