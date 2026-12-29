from pathlib import Path
import sys, json
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D/'.runtime'))
import duckdb
def connect():
 c=duckdb.connect(':memory:',config={'allow_unsigned_extensions':'false','autoinstall_known_extensions':'false','autoload_known_extensions':'false','threads':4,'memory_limit':'5GB'})
 for key in ['questions','documents']:
    p=D/'assets'/(key+'.parquet')
    if p.exists():c.read_parquet(str(p)).create_view(key)
 return c
def allq():
 c=connect();q=c.execute('select * from questions order by question_id')
 keys=[v[0]for v in q.description]
 return [dict(zip(keys,r)) for r in q.fetchall()]
