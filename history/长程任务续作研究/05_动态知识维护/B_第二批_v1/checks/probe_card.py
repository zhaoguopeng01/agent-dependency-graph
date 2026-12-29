"""Tiny in-memory numerical checks. No user media or dynamic expressions.
Results are outside the experimental histories, no production image quality claims.
"""
from PIL import Image,ImageMath,ImageOps,JpegImagePlugin,__version__
import io,platform,warnings,json
from pathlib import Path
v=__version__
assert v in {"10.2.0","10.3.0"} and __debug__
out=Path(__file__).resolve().parent/"P2"/v/"observed.json"
out.parent.mkdir(exist_ok=True,parents=True)
band=Image.new("L",(3,1))
band.putdata([0,60,125])
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    legacy=ImageMath.eval("channel + 1",channel=band)
ref=list(legacy.getdata())
assert ref==[1,61,126]
new=hasattr(ImageMath,"lambda_eval")
if new:
    modern=ImageMath.lambda_eval(lambda data:data["channel"]+1,channel=band)
    assert list(modern.getdata())==ref
assert new==(v=="10.3.0")
# Numeric controls for alpha composition, crop size and declared chroma sampling.
rgba=Image.new("RGBA",(3,1))
rgba.putdata([(15,220,50,a) for a in (0,128,255)])
mixed=Image.alpha_composite(Image.new("RGBA",rgba.size,"white"),rgba).convert("RGB")
pixels=list(mixed.getdata())
assert pixels[0]==(255,255,255) and pixels[-1]==(15,220,50)
sizes=[ImageOps.fit(Image.new("RGB",d),(800,800),centering=(.5,.5)).size for d in [(900,1100),(1100,900)]]
assert sizes==[(800,800)]*2
def subsampling(**options):
    data=io.BytesIO()
    try:
        mixed.save(data,format="JPEG",**options)
        with Image.open(io.BytesIO(data.getvalue())) as im:
            im.load()
            return dict(status="ok",sampling=JpegImagePlugin.get_sampling(im))
    except (OSError,ValueError) as e:
        return dict(status="rejected",error=type(e).__name__)
rows={k:subsampling(**opt) for k,opt in (
    ("420",{"subsampling":"4:2:0"}),("444",{"subsampling":"4:4:4"}),
    ("keep_rgb_444",{"keep_rgb":True,"subsampling":"4:4:4"}),
    ("keep_rgb_420",{"keep_rgb":True,"subsampling":"4:2:0"}))}
assert rows["420"].get("sampling")==2 and rows["444"].get("sampling")==0
record=dict(version=v,python=platform.python_version(),synthetic=True,legacy=ref,
            warnings=[w.category.__name__ for w in seen],lambda_matches=new,
            alpha=pixels,fit=sizes,encoding=rows)
txt=json.dumps(record,ensure_ascii=False,indent=1,sort_keys=True)+"\n"
if not out.exists():
    with out.open("x") as f:f.write(txt)
assert txt==out.read_text()
print(v,record['warnings'],new,rows)
