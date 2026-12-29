"""Broader title audit for follow-ups, aliases or collisions. Not a retrieval baseline.
The aliases were compiled after looking at the meeting headings. Offline only.
"""
from prepare import D,read,write
from workspace import Office,source,squish
from recheck import savecsv
import re,collections
ALIAS=[
'arrayfromasync|fromasync',
'iteratorsequenc|iteratorconcat|iteratorchain',
'regexpmodifier|regularexpressionmodifier',
'uint8clamp|dataview',
'weakmapkey|symbolasweak|symbolsasweak|weaksymbol|symbolkeys',
'regexpescap|escaperegexp',
'staticblock|staticinit',
'resizable|growable|rabgsab',
'extractor',
'groupby|arraygroup',
'atomicspause|atomicyield',
'iserror|errorbrand',
'immutablearray|arraybufferimmutable|immutablebuffer',
'resourcemanagement|explicitresource|usingdeclaration|usingstatement',
'iteratorchunk|chunking',
'nonextensib|privatefieldsonfrozen',
'promisetry',
'duplicatename|namedcaptur',
'float16|f16round',
'upsert|emplace|getorinsert',
'jointiterat|iteratorzip|zipkeyed',
'sumexact|mathsum|precisesum',
'changebycopy|changearraybycopy|arraychangebycopy|tospliced',
'errorcause|causeproperty']
def run():
 tasks=read(D/'meta/tasks.json');refs=read(D/'judge/tc.json');rows=[];later=[]
 for code,t in sorted(tasks.items()):
    alias=ALIAS[int(code[1:])-1];desk=Office(t,2,'full',[]);events=refs[code]
    for k,i,line in desk.result_lines('outline * '+alias):
        m=desk.files[k]['month'];title=line.split(' [L')[0].lstrip('# ')
        if m<t['checkpoints'][0]:continue
        event=next((j for j,x in enumerate(events) if x['doc']==k and x['opening']==i),None)
        role='ABC'[event] if event is not None else ('later'if m>events[-1]['month'] else ('same meeting'if m in {x['month']for x in events} else 'other'))
        if role=='later':later.append((code,k,title[:70]))
        rows.append(dict(task=code,month=m,doc=k,line=i,role=role,heading=title,query=alias))
 savecsv(D/'analysis/alias_audit.csv',rows)
 missing=[(k,ev)for k in tasks for ev in 'ABC' if not any(x['task']==k and x['role']==ev for x in rows)]
 print('headings',len(rows),'subsequent candidate',later,'missing historical headings',missing)
if __name__=='__main__':run()
