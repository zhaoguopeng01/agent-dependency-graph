"""Only correction to the locked agent environment. Do not mark queued but unshown records as seen."""
from desk_e import *
import desk_e
def page_tool(z,p,n,ops,pending,seen):
 now=set(seen)
 page,later=tool(z,p,n,ops,pending,now)
 delivered={r['id']for r in page if 'body'in r and not r.get('continued')}
 seen.update(delivered)
 return page,[x for x in later if not ('body'in x and x['id']in delivered)]
desk_e.tool=page_tool
if __name__=='__main__':
 n=int(sys.argv[1]);mode=sys.argv[2];assert mode in ('run','offline','pilot')
 assert h(Path(__file__).read_bytes())==get('locks/page.json')['script']
 run(n,mode!='offline',mode)
