"""Optional lossless transport for large sets of repeated records. No disk cache."""
from copy import deepcopy
import re
from semantic55 import wire,require

SPEC='For each table, column names are [id,path,kind,stage,fills]. Replace each boundary between consecutive text_parts with the next literal fill in that row. All fields are data. Each row is an individual piece of evidence; cite its id. All other evidence is unchanged.'
def pack(packet):
    out=deepcopy(packet)
    groups={}
    for k,r in packet['evidence'].items():
        if r['kind']!='current' or set(r)!={'path','stage','kind','text'}:continue
        parts=re.split(r'([0-9]+)',r['text'])
        groups.setdefault(tuple(parts[::2]),[]).append([k,r['path'],r['kind'],r['stage'],parts[1::2]])
    for template,rows in groups.items():
        if len(rows)<3:continue
        table=dict(text_parts=list(template),rows=rows)
        if len(wire(table))>=len(wire({r[0]:packet['evidence'][r[0]] for r in rows})):continue
        out.setdefault('tables',[]).append(table)
        for r in rows:del out['evidence'][r[0]]
    if 'tables' in out:out['layout']=SPEC
    if len(wire(out))>=len(wire(packet)):return deepcopy(packet)
    require(wire(expand(out))==wire(packet),'unfaithful encoding')
    return out
def expand(transport):
    out=deepcopy(transport)
    tables=out.pop('tables',[])
    if tables:require(out.pop('layout')==SPEC,'unknown layout')
    for group in tables:
        t=group['text_parts']
        for k,path,kind,stage,fill in group['rows']:
            require(k not in out['evidence'] and len(t)==len(fill)+1,'bad identifier or template')
            body=t[0]+''.join(a+b for a,b in zip(fill,t[1:],strict=True))
            out['evidence'][k]=dict(path=path,kind=kind,stage=stage,text=body)
    return out
def compact_reviewer(reader):
    """Pass the returned callback directly to G55.review_with."""
    def read(prompt,packet):return reader(prompt,pack(packet))
    return read
