"""Two independent questions: which action changes, which basis changes?"""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from score import AUDIT,parse,wire,require

def get(stem='g'):
    primary=json.loads((AUDIT/('inputs.json' if stem=='g' else 'plain.json')).read_bytes())['cases']
    first=parse(AUDIT/(stem+'.tsv'),primary)
    output={}
    for tag,p in primary.items():
        use=[i for i,a in zip(p['items'],first[tag]) if a['status'] in ('keep','replace')]
        if use:output[tag]=dict(p,items=use)
    return output

if __name__=='__main__':
    from semantic55 import AXIS
    for stem in ('g','plain'):
        dest=AUDIT/(stem+'_axis.json')
        raw=wire(dict(prompt=AXIS,cases=get(stem)))
        if '--initial' in sys.argv:
            with dest.open('xb') as f:f.write(raw)
        require(dest.read_bytes()==raw,'axis drift')
        print(stem,len(raw))
