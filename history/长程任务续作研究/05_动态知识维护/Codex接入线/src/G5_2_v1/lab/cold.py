"""Fresh Python consumer. Accepts only a private laboratory root. Never a network process."""
from pathlib import Path
import json,sys,os,re
LINE=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(LINE/q) for q in ('src/G5_2_v1','src/G4_rc4_v1','src/G4_rc6_v1','env/vendor')]

from g52 import fp,fmt,require
from vault52 import Vault52
if __name__=='__main__':
    p=Path(sys.argv[1])
    require(p==p.resolve() and p==Path.cwd() and p.parent.parent==LINE/'runtime'
            and p.name=='D' and re.fullmatch('codex-g-[A-Za-z0-9_-]+',p.parent.name)
            and Path(os.environ['HOME'])==p/'home'
            and p.stat().st_uid==os.getuid() and not p.stat().st_mode & 0o077,'unapproved restart')
    control=p/'pointer.json'
    require(not control.is_symlink() and control.stat().st_mode&0o077==0,'invalid pointer')
    seal=json.loads(control.read_text())
    with Vault52(p/'research.db',expected=seal['tip']) as db:
        g=db.restore(audit=True)
        require(g.scope==seal['scope'] and g.x['heads']['observer']['release']==seal['release'],'wrong snapshot')
        require(g.x['heads']['observer']['files']==seal['pins'],'unbound raw files')
        print(fmt(dict(head=fp(g._heads),actions=fp(g.x['actions']),scope=g.scope,tip=db.tip,read=dict(db.stats))))

