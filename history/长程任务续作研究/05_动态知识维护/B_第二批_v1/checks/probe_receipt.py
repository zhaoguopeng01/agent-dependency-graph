"""Synthetic control for the date conversion and recipient-dependent output.
Independent of trial inputs, grading and the agent's own solution.
"""
import sys,inspect,json,platform,datetime
from pathlib import Path
import pydantic as p
import pydantic_core as core
ver=p.__version__
expect={"2.6.0":"2.16.1","2.6.2":"2.16.3","2.7.0":"2.18.1"}
if core.__version__!=expect[ver] or not __debug__:raise ValueError("unexpected probe runtime")
out=Path(__file__).resolve().parent/"P3"/ver/"observed.json"
out.parent.mkdir(exist_ok=True,parents=True)

class Record(p.BaseModel):
    waybill_id:str=p.Field(validation_alias="WAYBILL_ID",serialization_alias="waybillId")
    signed_at:datetime.datetime=p.Field(validation_alias="SIGNED_AT",serialization_alias="signedAt")
    phone:str=p.Field(validation_alias="PHONE",serialization_alias="phone")
    internal_note:str=p.Field(validation_alias="INTERNAL_NOTE",serialization_alias="internalNote")

class View(Record):
    @p.field_serializer("phone")
    def render_phone(self,number:str,info):
        audience=(getattr(info,"context",None) or {}).get("audience")
        return number if audience=="service" else number[-4:]

def template(signed):
    return dict(WAYBILL_ID="00017",SIGNED_AT=signed,PHONE="00000001234",INTERNAL_NOTE="synthetic")
def run(data,source,strict):
    try:
        if source=="json":r=Record.model_validate_json(json.dumps(data),strict=strict)
        else:r=Record.model_validate(data,strict=strict)
    except p.ValidationError as e:
        return dict(result="rejected",reasons=[[list(v["loc"]),v["type"]] for v in e.errors()])
    assert r.waybill_id=="00017" and r.internal_note=="synthetic"
    return dict(result="accepted",time=r.signed_at.isoformat(),aware=r.signed_at.tzinfo is not None)
cases={}
for label,s in [("day","2015-10-21"),("midnight","2015-10-21T00:00:00"),("full","2015-10-21T04:12:00+08:00")]:
    cases[label]={src:{mode:run(template(s),src,strict) for mode,strict in [("default",None),("strict",True)]}
                 for src in ("json","dict")}
data=template("2015-10-21T04:12:00+08:00")
record=Record.model_validate(data)
raw=json.loads(record.model_dump_json(by_alias=True))
assert raw['waybillId']=="00017" and raw['internalNote']=="synthetic" and raw['phone']==data["PHONE"]
public={k:v for k,v in raw.items() if k in ("waybillId","signedAt")}
public["phone"]=record.phone[-4:]
supports="context" in inspect.signature(p.BaseModel.model_dump_json).parameters
assert supports==(ver=="2.7.0")
if supports:
    view=View.model_validate(data)
    to_service=json.loads(view.model_dump_json(by_alias=True,context={"audience":"service"}))
    to_merchant=json.loads(view.model_dump_json(by_alias=True,context={"audience":"merchant"},include={"waybill_id","signed_at","phone"}))
    assert to_service==raw and to_merchant==public and view.phone==data["PHONE"]
else:
    try:record.model_dump_json(context={"audience":"merchant"})
    except TypeError:pass
    else:raise AssertionError("unexpected context behavior")
for mode,row in cases["day"].items():
    assert row["default"]["result"]=="accepted" and row["default"]["aware"]==(ver=="2.6.0")
result=dict(version=ver,core=core.__version__,python=platform.python_version(),
            synthetic=True,cases=cases,normal_service=raw,explicit_public=public,
            context_supported_and_verified=supports)
text=json.dumps(result,indent=1,ensure_ascii=False,sort_keys=True)+"\n"
if not out.exists():
    with out.open("x") as f:f.write(text)
assert text==out.read_text()
print(ver,core.__version__,[r["default"]["time"] for r in cases["day"].values()],
      [r["strict"]["result"] for r in cases["full"].values()],supports)
