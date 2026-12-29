"""Small synthetic backend and mutability probes. Diagnostic only, never model input."""
import importlib.util,json,warnings
from pathlib import Path
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    import pandas as pd
assert importlib.util.find_spec("pyarrow") is None
p=Path(__file__).resolve().parent/'P1'/pd.__version__
assert pd.__git_version__==json.loads((p/'observed.json').read_bytes())['git']
def strings(future,storage="default"):
    with pd.option_context("future.infer_string",future):
        try:
            x=pd.Series(["0007",None]) if storage=="default" else pd.Series(["0007",None],dtype=storage)
        except ImportError as e:return {"type":"ImportError","msg":str(e)}
        assert x.iloc[0]=="0007" and pd.isna(x.iloc[1])
        return {"type":"ok","dtype":str(x.dtype),"backend":getattr(x.dtype,'storage',None)}
def groups(cow):
    d=pd.DataFrame({"x":[1,1,2],"y":[10,20,30]})
    with pd.option_context("mode.copy_on_write",cow),warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always")
        group=d.groupby("x")
        allcols=group.apply(lambda g: tuple(g.columns)).to_list()
        valuecols=group.apply(lambda g: tuple(g.columns),include_groups=False).to_list()
        d['y'][d.x==1]=0
        old=d['y'].tolist()
        d.loc[d.x==1,'y']=2
        assert d.y.tolist()==[2,2,30]
        return {"cow":cow,"default_group_columns":allcols,"exclude":valuecols,
          "chained":old,"loc":d.y.tolist(),"warnings":[w.category.__name__ for w in ws]}
data={"version":pd.__version__,"ordinary":strings(False),"future_auto":strings(True),
      "explicit_arrow":strings(False,"string[pyarrow]"),"python":strings(False,"string[python]"),
      "groupby_and_writeback":[groups(False),groups(True)]}
dest=p/"options.json"
body=json.dumps(data,ensure_ascii=False,indent=1)+"\n"
if not dest.exists():dest.write_text(body)
assert dest.read_text()==body
print(pd.__version__,data["ordinary"],data["future_auto"],data["explicit_arrow"]["type"],
      [x["chained"] for x in data["groupby_and_writeback"]])
