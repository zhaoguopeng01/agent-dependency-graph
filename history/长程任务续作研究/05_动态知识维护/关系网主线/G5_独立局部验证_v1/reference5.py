from cases5 import *
from hashlib import sha256
import gold_pkg,gold_conf
def expected(code):
    if code in PKG:return [gold_pkg.gold(p) for p in packages(code)]
    return gold_conf.gold(code)
def pin(p):return sha256(p.read_bytes()).hexdigest()
def validate():
    for line in (HERE/'gate.sha256').read_text().splitlines():
        h,f=line.split('  ',1);assert pin(HERE/f)==h
    for k in PKG:
        for r in json.loads((B/'selection.json').read_bytes())[k]['rows']:
            if r['v'].startswith('2.'):assert pin(B/k/r['name'])==r['sha']
def compare(code,n):
    from itertools import islice
    vals=expected(code)
    for coarse in ([False,True] if code in PKG else [False]):
        d={}
        for t,(name,raw) in enumerate(islice(inputs(code),n)):
            d=prepare(code,raw,d,coarse)
            jobs,out=recipe(code,d,coarse)
            for k,fn in jobs.items():d[k]=fn(d.__getitem__)
            for k in out:
                if d[k]!=vals[t][k]:
                    print(name,k,str(d[k])[:180],str(vals[t][k])[:180]);raise ValueError('adapter mismatch')
            assert set(out)==set(vals[t])
        print(code,coarse,'reference',n,'OK')
if __name__=='__main__':
    import sys
    validate()
    for code in sys.argv[1:]:compare(code,2)
