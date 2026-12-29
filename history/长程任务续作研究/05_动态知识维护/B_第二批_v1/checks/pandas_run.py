"""Post-selection behavioral check, kept outside the material shown to Sol."""
from pathlib import Path
import sys,json,zipfile,io,hashlib,platform,warnings,importlib.util,datetime
from decimal import Decimal
from xml.etree import ElementTree as ET
here=Path(__file__).resolve().parent
with warnings.catch_warnings(record=True) as captured:
    warnings.simplefilter("always")
    import pandas as pd
import numpy as np,openpyxl,xlsxwriter
ver=pd.__version__
assert ver in ("2.2.0","2.3.0") and importlib.util.find_spec("pyarrow") is None
assert np.__version__=="1.26.3"
F=here/"P1"/ver
F.mkdir(parents=True,exist_ok=True)
def convert(val):
    try:return Decimal(val)
    except Exception:return None
source="customer,channel,time,amount\n0007,web,2023-12-31T23:30:00-05:00,12.10\n,store,2024-01-01T00:15:00+09:00,3.70\n0012,,2024-01-31T16:00:00+00:00,4.05\n0000,web,2024-01-31T15:00:00+00:00,invalid\n"
d=pd.read_csv(io.StringIO(source),dtype={'customer':'string','amount':'string'})
d["month"]=pd.to_datetime(d["time"],utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m")
assert d["month"].tolist()==['2024-01','2023-12','2024-02','2024-01']
assert pd.isna(d["customer"].iloc[1]) and d["customer"].dropna().tolist()==["0007","0012","0000"]
d["money"]=d["amount"].apply(convert)
bad=d["money"].isna()
assert d.index[bad].tolist()==[3]
ok=d.loc[~bad].copy()
ok["channel"]=pd.Categorical(ok.channel,categories=["web","store","empty"])
counts=ok.groupby('channel',observed=False,dropna=False).size()
assert counts.tolist()==[1,1,0,1]
assert sum(ok.money,Decimal(0))==Decimal("19.85")
res=dict(pandas=ver,git=pd.__git_version__,python=platform.python_version(),platform=platform.machine(),
    numpy=np.__version__,openpyxl=openpyxl.__version__,xlsxwriter=xlsxwriter.__version__,pyarrow=False,
    import_warnings=[str(w.message).strip() for w in captured],synthetic_control=source,
    months=d['month'].tolist(),excluded=d.index[bad].tolist(),counts={str(k):int(v) for k,v in counts.items()},
    engines=[])
for engine in ("openpyxl","xlsxwriter"):
    buf=io.BytesIO()
    sample=pd.DataFrame({"decimal":ok.money.to_list(),"float_control":[float(a) for a in ok.money],
                       "integer_cents":[int(a*100) for a in ok.money]})
    sample.to_excel(buf,engine=engine,index=False)
    data=buf.getvalue()
    wb=openpyxl.load_workbook(io.BytesIO(data),read_only=True)
    matrix=[[[c.coordinate,c.data_type,str(c.value)] for c in r] for r in wb.active.iter_rows(min_row=2)]
    wb.close()
    xml=ET.fromstring(zipfile.ZipFile(io.BytesIO(data)).read('xl/worksheets/sheet1.xml'))
    raw={e.get('r'):e.get("t","n") for e in xml.iter() if e.tag.endswith('}c')}
    assert len(matrix)==3 and all(len(r)==3 and r[1][1]==r[2][1]=='n' for r in matrix)
    assert all((k=='s')==(raw[loc] in ('s','str','inlineStr')) for row in matrix for loc,k,val in row)
    filename=engine+".xlsx"
    if not (F/filename).exists():(F/filename).write_bytes(data)
    else:
        stored=zipfile.ZipFile(F/filename).read('xl/worksheets/sheet1.xml')
        assert stored==ET.tostring(xml) or stored==zipfile.ZipFile(io.BytesIO(data)).read('xl/worksheets/sheet1.xml')
    res['engines'].append(dict(engine=engine,matrix=matrix,cell_xml_types=raw,
                          sha256=hashlib.sha256((F/filename).read_bytes()).hexdigest()))
out=F/"observed.json"
if not out.exists():out.write_text(json.dumps(res,ensure_ascii=False,indent=2)+"\n")
assert json.loads(out.read_bytes())==res
print(ver,pd.__git_version__,[(x["engine"],x["matrix"][0]) for x in res["engines"]],res["counts"])
