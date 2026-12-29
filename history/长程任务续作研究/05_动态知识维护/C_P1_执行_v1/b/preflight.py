"""One deliberately unrelated, non-research subscription qualification after P1a."""
from pathlib import Path
import sys,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parents[1]/'C_信息关系网_最小验证_v1'))
import network_fixed as g
assert (root.parent/'a/accepted.json').is_file()
def main():
    print(g.identity(),flush=True)
    g.install()
    target=root/'preflight'/sys.argv[1]
    text,usage=g.isolated('仅返回数字，83加32。',g.obj(sum={'type':'integer'}),target,False)
    assert json.loads(text)==dict(sum=115)
    print(usage)
if __name__=='__main__':main()
