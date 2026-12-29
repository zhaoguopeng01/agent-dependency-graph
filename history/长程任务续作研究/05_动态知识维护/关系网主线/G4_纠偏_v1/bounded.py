"""G4-rc3.r2. One separate development attempt from genuine R2; never transports R3's rejected reply."""
from resume import *
from types import FunctionType
NEW=ROOT/'bounded'
NOTE="""本轮结构化回复（包括格式）上限4096词元。只登记本期会影响下一步的条件变化、易误用的旧条件和仍须延续的关键限制，建议不超过16项。原件本身已全量保留，稳定背景和操作细节可以直接回查，不重复摘录。逐字引文取最短能定位的片段。不得为控制篇幅拼接不同对象的规则。"""
class Short(Maintainer):
    def prepare(self,inp):return NOTE+'\n'+super().prepare(inp)
def where(k,a):return NEW if k==9 and a=='G' else spot(k,a)
def alternative(live):
    # Same runner and parent; only the note and receipt destination change.
    f=FunctionType(invoke.__code__,dict(invoke.__globals__,spot=where,Maintainer=Short))
    return f(9,'G',live)
def pin():
    return dict(version='G4-rc3.r2',parent=digest(LOCK),stop=digest(gate(9).with_name('stop.json')),
             code=digest(ROOT/'bounded.py'),check=digest(ROOT/'resume.py'),fixed=digest(spot(8,'G')/'receipt.json'),
             compare='单次独立开发分支，按相同科研判据与预算。未送交的旧稿不能计分。')
def check_alt():
    assert read(gate(9).with_name('stop.json'))==failed() and pin()==read(NEW/'pin.json')
    r=alternative(False);assert r['prev']==pin()['fixed']
    return r
def review():
    check_alt()
    for k in (7,8):assert read(gate(k))==check(k)
    key=ROOT/'review/science-mapping.json';path=ROOT/'review/science-blind.json'
    if not key.exists():
        salt=secrets.token_hex(32)
        put(key,{sha(salt+str(k)+a)[:10]:[k,a] for k in (7,8,9) for a in (ARMS if k!=9 else ('F','compact'))})
    mapping=read(key);rows={}
    assert sorted(mapping.values())==sorted([[k,a] for k in (7,8,9) for a in (ARMS if k!=9 else ('F','compact'))])
    for code,(k,a) in sorted(mapping.items()):
        r=read((NEW if a=='compact' else spot(k,a))/'receipt.json')
        rows[code]=dict(任务=r['id'],期次=r['t'],可见委托原件及本组上期稿=r['visible'],实际提交=r['writer'])
    if path.exists():assert read(path)==rows
    else:put(path,rows)
if __name__=='__main__':
    op=sys.argv[1]
    if op=='freeze':
        assert read(gate(9).with_name('stop.json'))==failed()
        put(NEW/'pin.json',pin());print(digest(NEW/'pin.json'))
    elif op=='live':
        assert read(gate(9).with_name('stop.json'))==failed() and pin()==read(NEW/'pin.json')
        tr.install();alternative(True);review()
    else:review()
