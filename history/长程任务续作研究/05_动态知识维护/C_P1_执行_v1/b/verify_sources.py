from experiment import *
import re,tarfile
s=g.read(BASE/'sources.json')
for key,r in s['refs'].items():
    f=P.parents[1]/r['path']
    assert sha(f)==r['sha256']
    if 'member'in r:
        with tarfile.open(f) as ar:
            txt=ar.extractfile(r['member']).read().decode()
    elif 'location'in r:
        idx=int(re.fullmatch(r'incoming\[(\d+)\].text',r['location'])[1])
        v=g.read(f)['incoming'][idx]
        assert v['location']==r['upstream']
        txt=v['text']
    else:txt=f.read_text()
    if 'lines_1based'in r:
        i,j=r['lines_1based'];txt='\n'.join(txt.splitlines()[i-1:j])
    assert txt==r['excerpt'],key
assert set(s['refs'])==set(x for v in s['by_pair'].values() for x in v['sources'])
print('Source files and excerpts:',len(s['refs']))
