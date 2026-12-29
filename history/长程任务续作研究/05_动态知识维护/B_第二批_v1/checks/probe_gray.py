"""A numerical post-review control for a specific 16-bit transparency statement.
10.3.0 writes five ordinary, valid grayscale PNGs, both versions read the identical bytes.
No user data, no external inputs. No assessment of the production template distribution.
"""
from PIL import Image,__version__
from pathlib import Path
import struct,io,json,hashlib,base64
assert __version__ in ("10.2.0","10.3.0") and __debug__
root=Path(__file__).resolve().parent/"P2"
v=[0,1,2,254,255,256,257,258,512,65535]
entries=[]
for key in [1,254,255,256,257]:
    path=root/"controls"/f"g{key}.png"
    if __version__=="10.3.0":
        path.parent.mkdir(exist_ok=True)
        grey=Image.frombytes("I;16",(len(v),1),struct.pack("<10H",*v))
        data=io.BytesIO()
        grey.save(data,format="PNG",transparency=key)
        if not path.exists():
            with path.open("xb") as f:f.write(data.getvalue())
    raw=path.read_bytes()
    with Image.open(io.BytesIO(raw)) as x:
        x.load()
        pixels=list(x.getdata())
        assert x.size==(len(v),1) and pixels==v and x.info["transparency"]==key
        rgba=x.convert("RGBA")
        alpha=list(rgba.getchannel("A").getdata())
        entries.append(dict(key=key,mode=x.mode,raw_samples=pixels,decoded_key=x.info["transparency"],
             hash=hashlib.sha256(raw).hexdigest(),expected_transparent=[key],
             converted_red=list(rgba.getchannel("R").getdata()),alpha=alpha,
             observed_transparent=[g for g,a in zip(pixels,alpha) if a==0]))
source=dict(pillow=__version__,encoded_by="10.3.0",synthetic=True,entries=entries)
dest=root/__version__/"gray.json"
text=json.dumps(source,indent=1,sort_keys=True)+"\n"
if not dest.exists():
    with dest.open("x") as f:f.write(text)
assert dest.read_text()==text
print(__version__,[(s['mode'],s['key'],s['observed_transparent'])for s in entries])
