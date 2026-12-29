"""Small, valid, non-interlaced greyscale control PNGs, generated from a fixed four-sample vector.
Test the same declared transparent shade at standard bit depths. No files supplied by users.
"""
import struct,io,zlib,json,hashlib
from pathlib import Path
from PIL import Image,__version__
assert __version__ in ("10.2.0","10.3.0") and __debug__
root=Path(__file__).resolve().parent/"P2"
def chunk(tag,blob):
    return struct.pack(">I",len(blob))+tag+blob+struct.pack(">I",zlib.crc32(tag+blob))
def vector(depth):
    values=[0,1,1,0] if depth==1 else [0,1,2,(1<<depth)-1]
    s="".join(format(x,"0%db"%depth) for x in values)
    s+="0"*((-len(s))%8)
    packed=int(s,2).to_bytes(len(s)//8,"big")
    raw=(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",4,1,depth,0,0,0,0))+
         chunk(b"tRNS",struct.pack(">H",1))+chunk(b"IDAT",zlib.compress(b"\x00"+packed))+chunk(b"IEND",b""))
    path=root/"controls"/("depth"+str(depth)+".png")
    if not path.exists():
        with path.open("xb") as f:f.write(raw)
    assert path.read_bytes()==raw
    return values,raw
rows=[]
for depth in (1,2,4,8):
    samples,raw=vector(depth)
    with Image.open(io.BytesIO(raw)) as x:
        x.load()
        assert x.size==(4,1) and x.info["transparency"]==1
        rgba=x.convert("RGBA")
        alpha=list(rgba.getchannel("A").getdata())
        rgb=Image.alpha_composite(Image.new("RGBA",rgba.size,"white"),rgba).convert("RGB")
        expect=[0 if p==1 else 255 for p in samples]
        white=[255 if p==1 else round(255*p/((1<<depth)-1)) for p in samples]
        rows.append(dict(depth=depth,samples=samples,mode=x.mode,key=1,
                         decoded=list(x.getdata()),expected_alpha=expect,observed_alpha=alpha,
                         expected_white=white,observed_white=list(rgb.getchannel("R").getdata()),
                         sha256=hashlib.sha256(raw).hexdigest()))
out=root/__version__/"depth.json"
body=json.dumps({"version":__version__,"synthetic":True,"rows":rows},indent=1,sort_keys=True)+"\n"
if not out.exists():
    with out.open("x") as f:f.write(body)
assert out.read_text()==body
print(__version__,[(r["depth"],r["mode"],r["observed_alpha"],r["observed_white"]) for r in rows])
