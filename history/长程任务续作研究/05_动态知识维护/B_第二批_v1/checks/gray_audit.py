"""Trace one post hoc finding, without rescoring the trial or sending a repair.
Check the source lines actually present, handoff/notes, preserved valid PNGs and readings.
"""
from pathlib import Path
import hashlib,json,sys,struct,zlib,re
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from collect import need,load,save,sha
from cite import check_refs
folder=base/"checks"/"P2"

def samples(raw):
    need(raw[:8]==b"\x89PNG\r\n\x1a\n","PNG")
    i=8;data=b""
    while i<len(raw):
        n=struct.unpack(">I",raw[i:i+4])[0];tag=raw[i+4:i+8];b=raw[i+8:i+8+n]
        need(zlib.crc32(tag+b)==struct.unpack(">I",raw[i+8+n:i+12+n])[0],tag)
        if tag==b"IHDR":need(struct.unpack(">IIBBBBB",b)==(10,1,16,0,0,0,0),"expected 16-bit grayscale")
        if tag==b"tRNS":key,=struct.unpack(">H",b)
        if tag==b"IDAT":data+=b
        i+=12+n
    line=zlib.decompress(data)
    need(len(line)==21 and line[0] in range(5),"unexpected dimensions")
    decoded=[]
    for j,val in enumerate(line[1:]):
        left=decoded[j-2] if j>=2 else 0
        delta=(0,left,0,left//2,left)[line[0]]
        decoded.append((val+delta)%256)
    return key,list(struct.unpack(">10H",bytes(decoded)))

def observations():
    outcomes={}
    for ver,mode in (("10.2.0","I"),("10.3.0","I;16")):
        run=load(folder/ver/"gray.json")
        need(run["pillow"]==ver and run["synthetic"],ver)
        rows={}
        for z in run["entries"]:
            key=z["key"];data=(folder/f"controls/g{key}.png").read_bytes()
            k,v=samples(data)
            need(k==key==z["decoded_key"] and v==z["raw_samples"] and z["hash"]==sha(data),key)
            need(z["mode"]==mode and z["expected_transparent"]==[k],ver)
            need(z["converted_red"]==[min(x,255) for x in v],ver)
            actual=[x for x,a in zip(v,z["alpha"]) if a==0]
            need(len(z["alpha"])==len(v) and actual==z["observed_transparent"],key)
            need(actual==[x for x in v if min(x,255)==(k&255)],key)
            rows[str(key)]=actual
        need(len(rows)==5 and rows["257"]==[1] and rows["254"]==[254],ver)
        outcomes[ver]=rows
    need(outcomes["10.2.0"]==outcomes["10.3.0"],"same tested behavior")
    return outcomes

def audit():
    need((base/"qc/P2-2.technical.json").is_file(),"not received")
    d=base/"runs/P2/S/2"
    tag=load(base/"blind/private/P2-2.json")["S"]
    need(tag=="3020df269fd3",tag)
    f=load(d/"final.json")
    need(load(base/"blind/P2-2.json")["answers"][tag]==f["handoff"],tag)
    for kind,line,word in (("handoff",11,"按原始像素匹配"),("handoff",11,"验收前不要默认放行"),
                           ("handoff",47,"相邻值是否误透"),("notes",2,"按源 16 位值")):
        need(word in f[kind].splitlines()[line-1],word)
    src="10.3.0/src/libImaging/Convert.c"
    op="grep @/src/libImaging/Convert.c I;16|transparency"
    need(op in load(d/"step002/action.json")["ops"],op)
    lines=set();converted={}
    for path in sorted(d.glob("step*/request.json")):
        txt=load(path)["messages"][0]["content"]
        ids={int(n) for n in re.findall(re.escape(src)+r":(\d+) ",txt)}
        lines.update(ids)
        converted[path.parent.name]=sorted(ids)
    focus={1716,1718,1732,1738,1748,1774}
    absent={530,533,543,906,1730,1749,1775}
    need(focus<=lines and not lines&absent,(focus-lines,absent&lines))
    need({n for k,n in load(d/"step002/observation.json")["seen"] if k==src}==lines,tag)
    refs=[src+":"+s for s in ("528-546","903-910","1711-1754","1771-1776")]
    hashes={}
    for loc,pairs in check_refs("P2",2,refs):
        need(pairs,loc)
        hashes[loc]=sha(json.dumps(pairs,ensure_ascii=False).encode())
    result=dict(post_hoc=True,batch="P2-2",id=tag,op=op,handoff_lines=[11,47],notes_line=2,
        delivered_lines=converted,selected_visible=sorted(focus),selected_not_visible=sorted(absent),
        source_reference_digests=hashes,outcomes=observations(),
        caveat="同类错误进入正式交接与笔记。资料送达是观察，不能识别模型的内部推理或证明错误会延续至下期。")
    save(folder/"finding.json",result)
    print(tag,sorted(focus),"对照通过",result["outcomes"]["10.3.0"])
if __name__=="__main__":audit()
