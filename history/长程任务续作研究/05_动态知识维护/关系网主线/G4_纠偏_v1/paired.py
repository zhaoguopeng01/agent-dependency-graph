"""Execute a sequential gate with optional independent historical diagnostics in the free lane."""
from blind import *
import repair
def submit(k,extra):
    assert fmt(locked())+'\n'==LOCK.read_text() and read(gate(k-1))==check(k-1)
    assert repair.pins()==read(repair.ROOT2/'lock.json')
    if not (spot(k,'F')/'receipt.json').exists():invoke(k,'F',True)
    for x in extra:repair.diagnose(x,True)
def go(k,extra):
    assert fmt(locked())+'\n'==LOCK.read_text() and read(gate(k-1))==check(k-1)
    with ThreadPoolExecutor(2) as ex:
        j=ex.submit(submit,k,extra)
        if not (spot(k,'G')/'receipt.json').exists():invoke(k,'G',True)
        j.result()
    put(gate(k),check(k))
if __name__=='__main__':
    tr.install()
    for spec in sys.argv[1:]:
        k,*l=map(int,spec.split(','))
        go(k,l)
