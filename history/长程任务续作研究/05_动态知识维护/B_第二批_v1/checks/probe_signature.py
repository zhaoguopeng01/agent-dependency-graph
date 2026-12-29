"""Follow-up compatibility diagnostic. Fixed call sites, no external template or data."""
from PIL import Image,ImageMath,__version__
from pathlib import Path
import warnings,json
assert __version__ in ("10.2.0","10.3.0")
band=Image.new("L",(1,1),7)
def record(f):
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always")
        try:r={"value":f().getpixel((0,0))}
        except TypeError as err:r={"error":type(err).__name__,"reason":str(err)}
        r["warnings"]=[x.category.__name__ for x in ws]
        return r
sample={
    "ordinary":record(lambda:ImageMath.eval("channel + 1",channel=band)),
    "options_keyword":record(lambda:ImageMath.eval("options + 1",options=band)),
    "options_inside_dictionary":record(lambda:ImageMath.eval("options + 1",{"options":band})),
}
path=Path(__file__).resolve().parent/"P2"/__version__/"signature.json"
data=json.dumps({"version":__version__,"synthetic":True,"runs":sample},indent=1,sort_keys=True)+"\n"
if not path.exists():
    with path.open("x") as f:f.write(data)
assert path.read_text()==data
print(__version__,sample)
