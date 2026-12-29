"""Offline input diagnostic, no model or rank cutoff. No phrases or terms from the answer."""
import time,json,statistics as st,sqlite3,collections,sys
from allocate import D,conn,read,save,label
from office import parsed_terms
def check():
 data=read(D/'allocation.json')['tasks']
 db=conn();db.execute('pragma cache_size=-160000')
 rows={}
 for k,t in data.items():
    q=parsed_terms(t['question']);ranks={}
    targets=set(t['packet']+[t['initial']])
    sql='select rowid from ft where ft match ? order by bm25(ft,3.0,1.0),rowid'
    n=0
    for n,(row,) in enumerate(db.execute(sql,(q,)),1):
        if row in targets:ranks[row]=n
    # Simulate the ordinary search stream's first page, with exact header and snippet formatting.
    from office import Library
    desk=Library(t,'full',[])
    desk.request(['search * '+t['question']])
    page=desk.trace[0]['seen'];desk.close()
    new=[ranks.get(i)for i in t['packet']]
    rows[k]=dict(num_results=n,first_prior_rank=ranks.get(t['initial']),new_rank=new,count_new=len(new),
     first_seen=len(page),first_new=sum(label(i)in page for i in t['packet']),first_all=all(label(i)in page for i in t['packet']),
     found_all=all(new),last=max(new)if all(new)else None)
 save(D/'analysis/lexical_diagnostic.json',rows)
 refs=read(D/'assessment/key.json')
 for name in ['update','process']:
    z=[r for k,r in rows.items()if refs[k]['family']==name]
    vals=[r['last'] for r in z if r['last']]
    print(name,'all targets in 1st page',sum(r['first_all']for r in z),'all reachable',len(vals),'median last rank if reachable',st.median(vals) if vals else None)
if __name__=='__main__':check()
