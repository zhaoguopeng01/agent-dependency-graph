"""Recheck stored numerical control results without network, model or optional libraries."""
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET
import json,zipfile,hashlib
here=Path(__file__).resolve().parent
def read(path):
    return json.loads((here/path).read_bytes())
def need(expr,x):
    if not expr:raise ValueError(x)
def check_workbook(path,row):
    need(hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"],path)
    with zipfile.ZipFile(path) as f:
        shared=[]
        if "xl/sharedStrings.xml" in f.namelist():
            shared=["".join(t.itertext()) for t in ET.fromstring(f.read("xl/sharedStrings.xml"))]
        xml=ET.fromstring(f.read("xl/worksheets/sheet1.xml"))
        cells={e.get("r"):e for e in xml.iter() if e.tag.endswith("}c")}
        need({k:e.get("t","n") for k,e in cells.items()}==row["cell_xml_types"],path)
        for j,s in enumerate(["12.10","3.70","4.05"],2):
            for col,money,kind in [("A",Decimal(s),"s"),("B",Decimal(s),"n"),("C",100*Decimal(s),"n")]:
                key=col+str(j)
                c=cells[key];typ=c.get("t","n");t="".join(c.itertext())
                if typ=="s":t=shared[int(t)]
                if kind=="s":need(typ in ("s","str","inlineStr") and t==s,(path,key))
                else:need(typ=="n" and Decimal(t)==money,(path,key))
                r=row["matrix"][j-2][ord(col)-65]
                need(r[:2]==[key,kind] and Decimal(r[2])==Decimal(t),(path,key))
def check():
    docs={x["v"]:x["commit"] for x in read("../data/gitdocs.json")}
    for v in ["2.2.0","2.3.0"]:
        d=Path("P1",v)
        r=read(d/"observed.json");b=read(d/"options.json")
        need(r["pandas"]==b["version"]==v and docs[v]==r["git"] and r["pyarrow"] is False,v)
        need(r['months']==["2024-01","2023-12","2024-02","2024-01"] and r["excluded"]==[3],v)
        need(r["counts"]=={"web":1,"store":1,"empty":0,"nan":1},v)
        need(b["explicit_arrow"]["type"]=="ImportError" and b["python"]["backend"]=="python",v)
        need(b["future_auto"]["type"]==("ImportError" if v=="2.2.0" else "ok"),v)
        need(b["groupby_and_writeback"][1]["chained"]==[10,20,30] and
             all(x['loc']==[2,2,30] for x in b["groupby_and_writeback"]),v)
        need([a["engine"] for a in r["engines"]]==["openpyxl","xlsxwriter"],v)
        for a in r["engines"]:check_workbook(here/d/(a["engine"]+".xlsx"),a)
    for v in ["10.2.0","10.3.0"]:
        r=read(Path("P2",v,"observed.json"))
        probe=read(Path("P2",v,"signature.json"))
        need(probe["version"]==v and probe["synthetic"],v)
        call=probe["runs"]
        need(call["ordinary"]["value"]==call["options_inside_dictionary"]["value"]==8,v)
        if v=="10.2.0":need(call["options_keyword"]["value"]==8,v)
        else:need(call["options_keyword"]["error"]=="TypeError" and
                  "multiple values for argument 'options'" in call["options_keyword"]["reason"],v)
        need(r["synthetic"] and r["version"]==v and r["legacy"]==[1,61,126] and
             r["lambda_matches"]==("DeprecationWarning" in r["warnings"])==(v=="10.3.0"),v)
        need(r["encoding"]["keep_rgb_420"]["status"]=="rejected" and
             r["encoding"]["keep_rgb_444"]["status"]=="ok" and r["fit"]==[[800,800]]*2,v)
    for v,core in [("2.6.0","2.16.1"),("2.6.2","2.16.3"),("2.7.0","2.18.1")]:
        r=read(Path("P3",v,"observed.json"))
        need(r["version"]==v and r["core"]==core and r["context_supported_and_verified"]==(v=="2.7.0"),v)
        for src in ["json","dict"]:
            day=r["cases"]["day"][src]
            need(day["default"]["time"]=="2015-10-21T00:00:00"+("+00:00" if v=="2.6.0" else ""),v)
            need(day["strict"]["result"]=="rejected",v)
            need(r["cases"]["full"][src]["strict"]["result"]==("accepted" if src=="json" else "rejected"),v)
        need(r["explicit_public"]==dict(phone="1234",waybillId="00017",signedAt="2015-10-21T04:12:00+08:00"),v)
        need(r["normal_service"]["internalNote"]=="synthetic" and r["normal_service"]["phone"]=="00000001234",v)
    print("独立行为核查存档一致，7 个隔离环境，4 份工作簿共 36 个数据单元格。")
if __name__=="__main__":check()
