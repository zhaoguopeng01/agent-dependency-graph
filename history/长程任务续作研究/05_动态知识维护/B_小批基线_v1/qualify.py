"""B development flight check, Sol only. No benchmark data and no paid API fallback."""
import sys, tempfile, json
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"04_第三阶段/开发实验_v3"))
import bridge
import isolated_client as cli

def main():
    if not __debug__: raise RuntimeError("run with assertions")
    info = bridge.identity("G")
    with tempfile.TemporaryDirectory(dir="/private/tmp",prefix="b1-ready-") as f:
        conf=cli.invoke("",bridge.GM,"medium",None,wd=Path(f),provider="openai",exe=cli.EXE,
                        env=cli.client_env(),timeout=40,init_only=True)
    print(info,conf,flush=True)
    if sys.argv[1:]==["live"]:
        path=HERE/"qualification"
        a,u=bridge.infer("G","只输出 73 减 26 的十进制整数结果，填入 value 字段。",bridge.obj(value={"type":"integer"}),path)
        assert json.loads(a)=={"value":47}
        bridge.put(path/"confirmed.json",dict(identity=info,config=conf,result=json.loads(a),cost=u))
        print(json.loads(a),u)
if __name__=="__main__":main()
