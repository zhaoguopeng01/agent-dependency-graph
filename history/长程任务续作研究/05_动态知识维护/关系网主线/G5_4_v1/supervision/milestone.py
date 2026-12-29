"""Read and candidate smoke check at stage one. Uses the new public interface."""
import sys,tempfile,hashlib,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from g54 import G54
with tempfile.TemporaryDirectory() as d:
    g=G54(Path(d).resolve())
    try:
        p='inputs/long.md';w='work/noise.md';q='work/w.md';u='work/carry.md'
        s='交接前言\n'+'样本读数为零点三。'*1100+'末尾🌿\n'
        g.publish(1,{p:s},'审读记录。')
        assert g.read(p)==s
        pages=g.stats()['open_pages']
        assert pages>=2
        row=g.read(p,lo=2,hi=2)
        assert row==s.splitlines(keepends=True)[1]
        g.write(w,'Reference long.md:2.')
        binding=g.inspect(w)
        assert binding['refs'][0]['position_sha']==hashlib.sha256(row.encode()).hexdigest()
        g.write(q,'The indigo arm stores seventeen filters for spectroscopy.\n')
        g.write(u,'First pass\n'+g.read(q))
        assert any(x['path']==q for x in g.inspect(u)['links'])
        g.write(q,'The indigo arm stores eighteen filters for spectroscopy.\n')
        review=g.review()
        assert u in review['union'] and u in review['candidates'] and not review['authorizations']
        print(json.dumps(dict(source=hashlib.sha256((Path(__file__).resolve().parents[1]/'g54.py').read_bytes()).hexdigest(),
            bytes=len(s.encode()),pages=pages,verified=binding['refs'][0]['verified'],
            changed_target_in_list=True,authorizations=review['authorizations']),indent=2))
    finally:g.close()
