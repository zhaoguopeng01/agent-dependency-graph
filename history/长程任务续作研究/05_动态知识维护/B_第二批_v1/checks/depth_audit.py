"""Check the four sub-16-bit grayscale controls and compare an independent libpng readback."""
from pathlib import Path
import json,zlib,hashlib,struct
from gray_audit import need,load,save,folder,sha,observations
def decode(raw):
    need(raw[:8]==b"\x89PNG\r\n\x1a\n","png")
    i=8;segments={}
    while i<len(raw):
        n=struct.unpack(">I",raw[i:i+4])[0];key=raw[i+4:i+8];data=raw[i+8:i+8+n]
        need(zlib.crc32(key+data)==struct.unpack(">I",raw[i+8+n:i+12+n])[0],key)
        need(key not in segments,key)
        segments[key]=data;i+=12+n
    need(list(segments)==[b'IHDR',b'tRNS',b'IDAT',b'IEND'],"control sequence")
    w,h,depth,color,compression,filtering,interlaced=struct.unpack(">IIBBBBB",segments[b'IHDR'])
    need(w==4 and h==1 and depth in (1,2,4,8) and not any((color,compression,filtering,interlaced)),depth)
    key=struct.unpack(">H",segments[b"tRNS"])[0]
    flat=zlib.decompress(segments[b"IDAT"])
    need(flat[0]==0 and len(flat)-1==(w*depth+7)//8 and key==1,key)
    mask=(1<<depth)-1
    pixels=[(flat[1+i*depth//8]>>(8-depth-(i*depth%8)))&mask for i in range(w)]
    return depth,pixels,key

def run():
    lib=load(folder/"libpng.json")
    need(len(lib["alpha"])==9 and lib["libpng"]=="1.6.50",lib.keys())
    observations()
    out=[]
    for ver in ["10.2.0","10.3.0"]:
        for x in load(folder/ver/"gray.json")["entries"]:
            expected=[0 if y==x["key"] else 255 for y in x["raw_samples"]]
            need(expected==lib["alpha"]["g"+str(x["key"])],x["key"])
        test=load(folder/ver/"depth.json")
        need(test["version"]==ver and [x["depth"] for x in test["rows"]]==[1,2,4,8],ver)
        for x in test["rows"]:
            name="depth"+str(x["depth"])
            raw=(folder/"controls"/(name+".png")).read_bytes()
            b,v,key=decode(raw)
            need(b==x["depth"] and key==x["key"] and v==x["samples"] and sha(raw)==x["sha256"],name)
            expect=[0 if y==key else 255 for y in v]
            need(expect==x["expected_alpha"]==lib["alpha"][name],name)
            white=[255 if p==key else round(255*p/(2**b-1)) for p in v]
            need(white==x["expected_white"] and len(x["observed_white"])==len(v),name)
            need((expect==x["observed_alpha"])==(b==8),name)
            need(x["observed_white"][1]=={1:255,2:85,4:17,8:255}[b],name)
            out.append(dict(version=ver,depth=b,white_correct=white==x["observed_white"],alpha_correct=expect==x["observed_alpha"],
                            white_at_key=x["observed_white"][1]))
    save(folder/"depth_check.json",dict(libpng=lib["libpng"],rows=out))
    print("9 份对照的预期透明度均与第二个解码器吻合。两版铺白后键值处亮度",[(x['depth'],x['white_at_key'])for x in out])
if __name__=="__main__":run()
