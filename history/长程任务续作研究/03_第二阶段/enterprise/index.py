"""Build a read-only local full-text index, without questions, annotations or answers.
One row for each unique text. Externally repeated doc_id values do not overwrite each other.
"""
from db import connect,D,duckdb
from fetch import fetch,checksum
import sqlite3, hashlib, time, sys, os, json,collections
DEST=D/'assets/office.sqlite'
def construct():
 tar=DEST.with_suffix('.building')
 if tar.exists() or DEST.exists():raise FileExistsError(str(tar))
 assert sqlite3.connect(':memory:').execute("select sqlite_compileoption_used('ENABLE_FTS5')").fetchone()==(1,)
 fetch('documents')
 db=connect()
 conn=sqlite3.connect(tar)
 conn.executescript("""
 PRAGMA journal_mode=DELETE;
 PRAGMA synchronous=NORMAL;
 PRAGMA cache_size=-400000;
 PRAGMA temp_store=memory;
 CREATE TABLE docs(id INTEGER PRIMARY KEY, src TEXT NOT NULL, name TEXT NOT NULL, raw TEXT NOT NULL, external_id TEXT NOT NULL, hash TEXT NOT NULL UNIQUE);
 CREATE VIRTUAL TABLE ft USING fts5(name,raw,content='docs',content_rowid='id',tokenize='unicode61 remove_diacritics 2');
 """)
 # Stable public aliases ordered by (SHA256, full text), never by expected relevance or source.
 # Duplicate ID, different text must be distinct. No deduplication of unrelated rows.
 hashes=db.execute("""select doc_id,source_type,title,sha256(content),sha256(doc_id||':'||sha256(content)) as u
 from documents order by u,doc_id,source_type,title""").fetchall()
 assert len(hashes)==511962
 idmap={h:i for i,(_,_,_,_,h) in enumerate(hashes,1)}
 assert len(idmap)==len(hashes)
 del hashes
 res=db.execute("select source_type,title,content,doc_id,sha256(doc_id||':'||sha256(content)) from documents")
 count=0;start=time.time()
 while True:
    batch=res.fetchmany(2048)
    if not batch:break
    conn.executemany('insert into docs values(?,?,?,?,?,?)',((idmap[h],src,t,v.replace(chr(0),' '),doc,h)for src,t,v,doc,h in batch))
    count+=len(batch)
    if count%65536==0:conn.commit();print(count,round(time.time()-start),flush=True)
 conn.commit()
 assert count==len(idmap)
 conn.executescript("""CREATE INDEX ext ON docs(external_id);
 CREATE INDEX sr ON docs(src,id);
 """)
 print('indexing',count,round(time.time()-start),flush=True)
 conn.execute("insert into ft(rowid,name,raw) select id,name,raw from docs order by id")
 conn.commit()
 seal(conn,tar,count,start)
def seal(conn,tar,count,start):
 print('validating',round(time.time()-start),flush=True)
 conn.execute("insert into ft(ft, rank) values('integrity-check',1)")
 assert conn.execute('PRAGMA quick_check').fetchall()==[('ok',)]
 assert conn.execute('select count(*),sum(length(raw)) from docs').fetchone()==(511962,2464987973)
 conn.commit()
 conn.execute('pragma optimize')
 by=dict(conn.execute('select src,count(*) from docs group by src').fetchall())
 conn.close()
 tar.rename(DEST)
 out={'sha256':checksum(DEST),'records':count,'nul_rule':'Replace NUL with space in 37 public records before indexing. Hash refers to the unmodified original.','by_source':by,'size':DEST.stat().st_size,'sqlite':sqlite3.sqlite_version,'duckdb':duckdb.__version__}
 (D/'index.json').write_text(json.dumps(out,indent=2)+'\n')
 print('done',out,round(time.time()-start))
if __name__=='__main__':construct()
