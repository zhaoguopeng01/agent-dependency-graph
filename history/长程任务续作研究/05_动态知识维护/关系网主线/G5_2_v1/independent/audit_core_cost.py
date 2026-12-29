"""Same source, tiny edit, immutable commits. Diagnostic, not a throughput test."""
import sys,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from g52 import G52,fmt
from vault52 import Vault52

def run():
    n=G52()
    snapshots=[]
    with Vault52() as v:
        for i in range(1,65):
            n.publish('manual.md',i,'复测误差 '+str(i))
            root=v.commit(n)
            if i in {8,16,32,64}:
                c=n.x['sources']['manual.md']
                snapshots.append(dict(versions=i,store_bytes=v.size(),source_metadata_bytes=len(fmt(c).encode()),
                    redundant_history_lineage_bytes=sum(len(fmt(h['lineage']).encode()) for h in c.get('past',[]) if isinstance(h,dict) and 'lineage' in h)))
                loaded=v.restore(root)
                assert loaded.locate('manual.md')['text']=='复测误差 '+str(i)
                assert loaded.compare_versions('manual.md')['versions'][0]['text']=='复测误差 '+str(i-1)
    return dict(sources={p:hashlib.sha256((HERE/p).read_bytes()).hexdigest() for p in ['g52.py','vault52.py']},snapshots=snapshots)

if __name__=='__main__':
    assert __debug__
    print(json.dumps(run(),indent=1))
