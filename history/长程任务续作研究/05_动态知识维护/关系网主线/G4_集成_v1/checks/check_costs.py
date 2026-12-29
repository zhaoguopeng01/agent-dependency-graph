"""Local diagnostics. Use once to archive a series, stdout only on later runs."""
from checks import check_e, check_lvk, check_air
from pathlib import Path
import hashlib, json

def run():
    record=dict(source={p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in
        ('core.py','adapt_e.py','adapt_air.py','adapt_lvk.py','checks/check_air.py','checks/check_lvk.py','checks/check_e.py')})
    record['e']=check_e.costs()
    record['lvk']=check_lvk.benchmark()
    record['air']=check_air.benchmark()
    assert len({v['sha256'] for v in record['air']['sizes'].values()})==1
    print(record['e'],record['lvk']['medians'],record['air']['medians'])
    return record

if __name__=='__main__':run()
