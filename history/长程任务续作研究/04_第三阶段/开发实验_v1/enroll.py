"""Pre-outcome recruitment. Stable order within software and scheduling, never ranked by changes."""
from bridge import *
from collections import Counter
SEED="S3-dev-v1"
PYPI={"orjson":"ijl","lxml":"lxml","polars":"pola-rs","ujson":"ultrajson","msgspec":"jcrist","rapidfuzz":"rapidfuzz","duckdb":"duckdb","pyarrow":"apache","shapely":"shapely","zstandard":"indygreg"}
NPM={"vite":"vitejs","eslint":"eslint","prettier":"prettier","webpack":"webpack","typescript":"microsoft","stylelint":"stylelint","esbuild":"evanw","vitest":"vitest-dev","rollup":"rollup","astro":"withastro"}
MEETING={
"pyconde-pydata-2025":"pyconde","pyconjp2024":"pyconjp","coscup-2022":"coscup","robocon-2024":"robotframework","sotm2024":"openstreetmap","alsa-meeting-2025":"alsa",
"pydata-paris-2024":"pydata-paris","devconf-us-2024":"devconf","pyconhk2024":"hkpython","pyconuk-2025":"pyconuk","juliacon2024":"julialang","djangocon-us-2025":"djangocon-us",
"ftc-san-francisco-2025":"fundingcommons","open-source-conference-2025":"opensourceconference","abcpt-2025":"adoptingbtc","djangocon-africa-2025":"djangocon-africa","charmed2025":"charmed",
"sotm2025-osm-science":"openstreetmap","pyconde-pydata-berlin-2023":"pyconde","pydata-london-2026":"pydata-london"}
STREAMS=[("S","pypi",PYPI),("S","npm",NPM),("T","pretalx",MEETING)]
CUTS=["2024-03-31","2024-09-30","2025-03-31","2025-09-30"]
def order():
    out=[]
    for domain,src,d in STREAMS:
        for slug,org in d.items():
            key=src+'/'+slug
            out.append(dict(domain=domain,src=src,slug=slug,org=org,key=key,rank=sha(SEED+'|'+key)))
    return sorted(out,key=lambda x:(x['domain'],x['rank']))
if __name__=='__main__':
    p=ROOT/'enrollment.json'
    if not p.exists():
        put(p,dict(utc=utc(),seed=SEED,cuts=CUTS,candidates=order(),protocol_sha=sha((ROOT/'取样约定.md').read_bytes()),code=sha(Path(__file__).read_bytes())))
    z=read(p)
    assert z['candidates']==order() and z['protocol_sha']==sha((ROOT/'取样约定.md').read_bytes())
    for k in ['S','T']:print(k,', '.join(x['key'] for x in z['candidates'] if x['domain']==k))
