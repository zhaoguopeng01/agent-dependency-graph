"""Post-hoc: preserve the old reminder for both alternatives. No new calls."""
from local14 import *
from audit_targets14 import report as grade
def report():
    r=read(HERE14/'actions_result.json')
    full=r['preregistered']['full']
    merge={arm:{ev:list(dict.fromkeys(old+full[arm]['positions'][ev])) for ev,old in full['old']['positions'].items()}
           for arm in ['direct','action']}
    out=grade(merge)['full']
    require(all(set(v)==set(r['operational']['positions'][k]) for k,v in merge['action'].items()),'runtime mismatch')
    return out
if __name__=='__main__':write(HERE14/'comparison_result.json',report())
