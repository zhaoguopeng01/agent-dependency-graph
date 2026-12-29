"""Data-only transformations. No package is ever installed from the release corpus."""
from pathlib import Path
import xml.etree.ElementTree as ET
import calendar, hashlib, re, json
from collections import defaultdict
from datetime import datetime
import itertools
import random

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
Q=12
def sha(v):
    return hashlib.sha256(v if isinstance(v,bytes) else v.encode()).hexdigest()
def dump(z):
    return json.dumps(z,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def save(path,z):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(z,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
def rankrand(*args):
    return int(sha(dump(args))[:16],16)
def leagues():
    for p in sorted(DATA.glob("football_*.json")):
        obj=json.loads(p.read_bytes())['data']
        rows=[]
        for n,x in enumerate(obj['matches']):
            h,v=x['score']['ft']
            rows.append(dict(id='M'+str(n+1).zfill(3),date=x['date'],home=x['team1'],away=x['team2'],h=h,v=v))
        yield p.name,obj['name'],sorted(rows,key=lambda r:(r['date'],r['id']))
def packages():
    for p in sorted(DATA.glob('pypi_*.json')):
        releases=json.loads(p.read_bytes())
        rows=[]
        for version,values in releases['releases'].items():
            sds=[v for v in values if v['packagetype']=='sdist' and v['upload_time']<'2025-07-01' and v['upload_time']>='2010-01-01']
            if not sds:continue
            x=min(sds,key=lambda r:(r['upload_time_iso_8601'],r['filename']))
            rows.append(dict(id=version, date=x['upload_time_iso_8601'], size=x['size'],file=x['filename']))
        yield p.name,releases['info']['name'],sorted(rows,key=lambda r:(r['date'],r['id']))
def rfc_catalog():
    x=ET.parse(DATA/'rfc-index.xml')
    for t in x.iter():t.tag=t.tag.split('}')[-1]
    lines=[]
    for r in x.findall('rfc-entry'):
        try:
            dt=datetime.strptime(r.findtext('date/year')+' '+r.findtext('date/month'),'%Y %B').strftime('%Y-%m')
        except (ValueError,TypeError):
            continue
        if dt<'1990-01' or dt>'2025-12' or not r.findtext('title'):continue
        lines.append(dict(id=r.findtext('doc-id'),date=dt,title=' '.join(r.findtext('title').split()),
                     updates=[i.text for i in r.findall('updates/doc-id')],obsoletes=[i.text for i in r.findall('obsoletes/doc-id')]))
    return sorted(lines,key=lambda t:(t['date'],t['id']))
def accepted(r,cap):
    return bool(re.fullmatch(r'\d+(\.\d+){1,3}',r['id'])) and r['size']<=cap
