"""Export only raw inputs, actual decision and evidence ids to outcome reviewers."""
import runpy
globals().update({k:v for k,v in runpy.run_path(str(__import__("pathlib").Path(__file__).with_name("run.py"))).items() if not k.startswith("_")})
import secrets
def blind(ks,label):
    folder=ROOT/'review'
    key=folder/(label+'-mapping.json')
    path=folder/(label+'-blind.json')
    for k in ks:assert read(gate(k))==check(k)
    if not key.exists():
        salt=secrets.token_hex(32)
        put(key,{sha(salt+str(k)+a)[:10]:[k,a] for k in ks for a in ARMS})
    mapping=read(key)
    assert set(map(tuple,mapping.values()))=={(k,a) for k in ks for a in ARMS}
    rows={}
    for code in sorted(mapping):
        k,a=mapping[code];s=read(spot(k,a)/'receipt.json')
        rows[code]=dict(任务=s['id'],期次=s['t'],可见委托原件及本组上期稿=s['visible'],实际提交=s['writer'])
    if path.exists():assert read(path)==rows
    else:put(path,rows)
if __name__=='__main__':
    blind([int(k) for k in sys.argv[2:]],sys.argv[1])
