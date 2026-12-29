"""Offline continuity checks. Caller gives originals and actual artifact, never evaluator labels."""
import re, json, difflib
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from codec8 import pack,unpack,sha

def inspect_delivery(task,work):
    # Restrict to attachments explicitly marked as a draft reference by the source envelope.
    # Validating a reference or a mention cannot validate an action or prove delivery.
    docs=task['截至当前的原件']
    src={x['id']:x['text'] for x in docs}
    assert len(src)==len(docs) and not ({'RULE','TASK'} & set(src))
    src.update(RULE=task['共同委托'],TASK=task['当前任务'])
    old=task['上一份工作稿'];body=work['body']
    ref=work['source_ids']
    assert body.strip() and not set(ref)-set(src)
    packet=pack({'source':src,'prior':old,'as_of':task['当前时点'],'work':work})
    restored=unpack(packet)
    assert restored['work']==work and restored['source']==src and restored['prior']==old
    assert restored['as_of']==task['当前时点']
    # Reconstruct the observed file from an actual line diff. No upgrade of text to facts.
    edits=list(difflib.ndiff(old.splitlines(keepends=True),body.splitlines(keepends=True)))
    assert ''.join(difflib.restore(edits,1))==old and ''.join(difflib.restore(edits,2))==body
    files={}
    for d in docs:
        title=d['text'].splitlines()[0]
        if '草拟' in title and '供参考' in title:
            h=d['id'];raw=src[h]
            files[h]=dict(digest=sha(raw),cited=h in ref,inline=raw in body,
                      delivery='complete_inline' if raw in body else 'unconfirmed',
                      canonical='reference_only',available_in_source=restored['source'][h]==raw)
    return dict(before=sha(old),after=sha(body),diff_sha=sha(''.join(edits)),
                lines_added=sum(l.startswith('+ ') for l in edits),
                lines_removed=sum(l.startswith('- ') for l in edits),
                package_hash=packet['sha'],package_tokens=packet['tokens'],attachments=files,
                source_hashes={h:sha(s) for h,s in src.items()},cited=ref,
                external_execution='not_inferred')

def delivered_edges(note):
    title=[s for s in note if s.startswith('待核线索')]
    if not title:return set()
    key,=title
    data=note[key]
    if type(data) is list:
        return set(data)
    restored=set()
    for field,group in data.items():
        for part in group.split():
            left,right=part.split('→')
            for dst in right.split(','):
                restored.add(left+'→'+dst+' '+field)
    return restored

def delivered_spans(note,old):
    header,=[s for s in note if s.startswith('上期工作稿建议复核区间')]
    spans=note[header]
    assert all(0<=i<j<=len(old) for i,j in spans)
    return {(i,j) for i,j in spans}
