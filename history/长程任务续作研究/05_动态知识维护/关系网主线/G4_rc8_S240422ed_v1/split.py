"""Prepare the independent subject feeds before any work. No tags from reviewers."""
from pathlib import Path
from hashlib import sha256
import json,sys,re
P=Path(__file__).resolve().parent
S=P.parent/'G4_rc8_环境补查_v1'
E=P.parents[1]/'E_有效性维护_v1'
def read(k):return json.loads(k.read_bytes())
def freeze(f,x):
    b=(json.dumps(x,ensure_ascii=False,indent=1)+'\n').encode()
    if sys.argv[1:]==['build']:
        with f.open('xb') as out:out.write(b)
    assert f.read_bytes()==b
def main():
    q=read(S/'档案核对.json')
    raw=E/'data/asof.json';assert sha256(raw.read_bytes()).hexdigest()==read(S/'challenge/sky_check.json')['sha256']
    rows=read(raw);seen=set()
    freeze(P/'archive/brief.json',dict(task=read(S/'核对委托.json')['A']))
    for k,level in enumerate(q['windows'],1):
        day=level['endUTC']
        docs=[]
        for r in rows:
            if not '2024-04-22'<=r['utc'][:10]<=day:continue
            if not re.search(r'S240422ed|EP240426a\b',r['title']+'\n'+r['body'],re.I):continue
            assert set(r)=={'id','utc','title','body'}
            docs.append(r)
        assert {r['id'] for r in docs}==set(level['allow']) and len(docs)==level['all']
        add=[r for r in docs if r['id'] not in seen]
        assert len(add)==level['new']
        freeze(P/f'archive/T{k}.json',dict(through=day,arrival=add))
        print(k,day,len(add),len(docs))
        seen=set(level['allow'])
if __name__=='__main__':main()
