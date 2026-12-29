"""Archive diagnostics, separate from its value for any given decision."""
from pathlib import Path
import sys
from collections import Counter
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from shelf import ReleaseShelf
from collect import need,save,load
from cite import rubric,parse
def measure(project):
    shelf=ReleaseShelf(project,2)
    seen_files=set();seen_text=set();seen_contents=set()
    rows=[];previous=set();prior_text=0;prior_files=0
    for t in (1,2):
        versions=[row['v'] for row in shelf.rows if row['stage']<=t]
        new=[row['v'] for row in shelf.rows if row['stage']==t]
        totals=Counter();version=shelf.versions[len(versions)-1]
        for key,value in shelf.files.items():
            v,path=key.split("/",1)
            if v not in versions:continue
            digest=shelf.hashes[key];flag=(path,digest)
            totals["files"]+=1
            totals["bytes"]+=shelf.sizes[key]
            if v==version:totals["current_files"]+=1
            seen_files.add(flag)
            if type(value) is not str:continue
            totals["texts"]+=1
            totals["chars"]+=len(value)
            if v==version:totals["current_chars"]+=len(value)
            if flag not in seen_text:
                totals["added_texts"]+=1;totals["added_chars"]+=len(value)
                seen_text.add(flag)
            if digest not in seen_contents:
                totals["added_unique_chars"]+=len(value);seen_contents.add(digest)
        totals["unique_chars"]=totals["added_unique_chars"]+(rows[-1]["unique_chars"] if rows else 0)
        totals["path_chars"]=totals["added_chars"]+prior_text
        totals["path_texts"]=len(seen_text)
        totals["path_files"]=len(seen_files)
        totals["added_files"]=len(seen_files)-prior_files
        prior_text=totals["path_chars"];prior_files=len(seen_files)
        keys=rubric(project,t)
        if t==2:need(set(keys)==previous,"需单列新增与退出项")
        previous=set(keys)
        roles=Counter(z["change"] for z in keys.values())
        refs={(v,f) for item in keys.values() for ref in item["refs"] for v,f,i,j in [parse(ref)]}
        need(all(v in versions and v+"/"+f in shelf.files for v,f in refs),project)
        row=dict(project=project,stage=t,version=version,versions=versions,new=new,cutoff=shelf.rows[len(versions)-1]["utc"],
                 roles=dict(roles),reference_version_files=len(refs),reference_paths=len({f for v,f in refs}),
                 reference_versions=sorted({v for v,f in refs}),**totals)
        need(row['chars']>=row['path_chars']>=row['unique_chars']>0 and
             row["path_chars"]>=row["current_chars"]>0,project)
        rows.append(row)
    return rows

def report():
    rows=[row for p in ("P1","P2","P3") for row in measure(p)]
    save(root/"checks"/"archive_volume.json",dict(
        definitions={"files":"每个版本中实际可用的归档文件，含非文本。不同版本可能重复。",
         "texts":"不含空字节、能按 UTF-8 解码的版本文件。chars 是其字符总数。",
         "path":"按相对路径与整文件 SHA256 合并，仅去掉此口径下完全相同的文件。",
         "unique_chars":"按整文件 SHA256 合并，不区分路径。仍可能存在大量相同段落。",
         "added":"和上一期合并后新出现的版本文件或字符，首期是整个历史。",
         "reference":"预先列出的参考出处，不代表最低使用数、实际阅读量或知识数量。",
         "roles":"固定业务检查项，四组共用。update 是环境或依据改变，未必必须改行动。"},rows=rows))
    for r in rows:
        print(r["project"],r["stage"],r["version"],r["files"],r["path_files"],r["chars"],r["path_chars"],r["unique_chars"],r["reference_paths"],r["roles"])
if __name__=="__main__":report()
