"""Pre-flight and ongoing separation checks. Offline. Does not request predictions."""
from allocate import D,conn,read,save,label,sha,INDEX,checksum
from office import Library,ids
from db import connect
import json,sys,time,hashlib
def verify_input():
 from fetch import fetch
 fetch('questions');fetch('documents')
 assert checksum(INDEX)==read(D/'index.json')['sha256']
 ref=read(D/'assessment/key.json');p=read(D/'allocation.json')
 assigned={i for t in p['tasks'].values() for i in [t['initial']]+t['packet']}
 assert len(assigned)==86 and not assigned&set(p['background'])
 raw=conn();z=0
 for k,t in p['tasks'].items():
    t1=ids(t,'initial',p['background']);t2=ids(t,'small',p['background'])
    assert len(t1)==512 and len(t2)==5120 and t1<t2
    assert assigned&t1=={t['initial']} and assigned&t2=={t['initial'],*t['packet']}
    docs=ref[k]['docs'];anchor=ref[k]['anchor']
    for i in [t['initial']]+t['packet']:
        h,src,name,body=raw.execute('select hash,src,name,raw from docs where id=?',(i,)).fetchone()
        expected=docs[label(i)]
        assert h==expected['hash'] and src==expected['source'] and name==expected['title']
        assert len(body)==expected['size']
        if anchor and i!=t['initial']:assert anchor in body
        z+=1
 raw.close();print('verified',len(p['tasks']),'project assignments',z,'unique reference documents')
def verify_all_rows():
 # Compare all logical rows, not just the stored file and counts. Hash includes ID and unmodified content.
 db=connect();c=conn()
 rows=db.execute('select doc_id,source_type,title,sha256(content),sha256(replace(content,chr(0),chr(32))) from documents').fetchall()
 hashes={sha(i+':'+h):(i,src,t,repl)for i,src,t,h,repl in rows}
 del rows
 assert len(hashes)==511962
 for h,i,src,t,raw in c.execute('select hash,external_id,src,name,raw from docs'):
    assert (i,src,t,sha(raw))==hashes.pop(h)
 assert not hashes
 print('all 511962 indexed records match originals under NUL replacement')
def test_office():
 p=read(D/'allocation.json')
 t=p['tasks']['qst_0411']
 n=t['packet'][0]
 for arm in ['initial','small','full','repeat','fresh','evidence']:
    view=Library(t,arm,p['background'],'test fixture' if arm not in ('initial','fresh')else '')
    assert (view.doc(n)is None)==(arm=='initial')
    text=view.request(['find * "dp-132-usw"'])
    assert len(view.trace[0]['seen'])==(1 if arm=='initial' else 2)
    assert view.request(['page 1'])==text
    assert 'Unknown collection'in view.request(['list unknown'])
    assert 'No file with that ID'in view.request(['read ../../assessment/key.json'])
    assert 'Invalid find syntax'in view.request(['find * "broken'])
    seen=set()
    z=view.request(['read *'])
    stream=view.trace[-1]['created'][0]
    for j in range(5):
        seen.update(view.trace[-1]['seen']);z=view.request(['more '+stream])
    assert len(seen)>5
    view.close()
 v=Library(t,'full',p['background'])
 d=v.request(['find * warming AND token']); stream=v.trace[-1]['created'][0]
 first=set(v.trace[-1]['seen']);assert len(first)>5
 d2=v.request(['more '+stream]);assert d!=d2 and not first&set(v.trace[-1]['seen'])
 v.close()
 print('verified full indexing, unlimited traversal and absence of withheld files at the first checkpoint')
if __name__=='__main__':
 verify_input();test_office()
 if '--rows'in sys.argv:verify_all_rows()
