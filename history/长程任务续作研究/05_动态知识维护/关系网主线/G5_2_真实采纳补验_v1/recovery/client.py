"""Native memory read errors must be visible to the caller. No argument rewriting.
Everything stays in the per-run test home. The native memory backend itself
rejects absolute paths before opening files. Do not grant additional reads.
"""
from pathlib import Path
import json,re,sys,os
from collections import Counter
from unittest.mock import patch
R=Path(__file__).resolve().parent
H=R.parent
sys.path[:0]=[str(H/'suppl'),str(H/'checks')]
import run_profile as prior
import host,readers,funded,joint
from host import check,digest,js,fp,outs,normal,hashb
from paired import get,write
from verify_lab import verify_one
from batch import sha
original_ops=funded.operations
original_reader=joint.verify_reader
native={'list','read','search'}
def local_abs(base,name):
    if type(name) is not str or not name.startswith('/'):return False
    if not re.fullmatch(r'/private/tmp/g52_[A-Za-z0-9_]+/isolated/ch/memories',str(base)):return False
    root=str(base)
    if not (name==root or name.startswith(root+'/')):return False
    if any(t in name for t in ('//','..','\0','\\','\r','\n','\t')) or len(name)>200:return False
    return Path(name).is_relative_to(base)
def safe_operations(l,items,obj,row):
    upstream=[];retained=[]
    for item in items:
        if item.get('type')=='function_call' and item.get('namespace')=='memories':
            a=json.loads(item['arguments']);x=a.get('path') or ''
            check(not l.d and item['name'] in native and type(x) is str,'only native memory reads in A')
            if local_abs(l.b.home/'memories',x):
                check(any(z.get('name')=='memories' and z['type']=='namespace' and
                     any(t.get('name')==item['name'] for t in z['tools']) for z in obj['tools']),'memory not available')
                retained.append(item)
                continue
        upstream.append(item)
    original_ops(l,upstream,obj,row)
    if retained:
        # Only the cross-check is split. The exact returned items are passed
        # to native Codex, including the invalid path, once and unchanged.
        row['expect_native_rejection']=[t['call_id'] for t in retained]
        row['approved_calls']=[[z.get('namespace'),z['name']] for z in items if z.get('type')=='function_call']
        check(len(row['approved_calls'])<=16,'tool batch limit')
def classify(r):
    data=[]
    for j,q in enumerate(r['requests']):
        if 'phase' not in q:continue
        forced=set(q.get('expect_native_rejection',[]))
        for z in q.get('visible_output',{}).get('calls',[]):
            if z.get('namespace')!='memories':continue
            assert r['arm']=='A' and z['name'] in native
            k=z['call_id']; args=json.loads(z['arguments'])
            assert j+1<len(r['requests'])
            after=r['requests'][j+1]
            assert all(after['metadata'].get(t)==q['metadata'].get(t) for t in ('thread_id','turn_id'))
            assert k in after['forward']['tool_ids'] and k in after['request']['output_ids']
            got,=[a for a in after['first_receipts'] if a['id']==k]
            out=got['output']
            assert got['output_hash']==digest(out)
            assert got['norm_hash'] in [e['norm_hash'] for e in after['request']['items'] if e.get('call')==k]
            text=str(out).strip()
            path=args.get('path')
            category='lookup'
            if k in forced:
                assert text==f"path '{path}' must stay within the memories root",text[:200]
                assert path.startswith('/private/tmp/g52_') and '/isolated/ch/memories' in path
                category='invalid_absolute'
                forced.remove(k)
            elif path and text in (f"path '{path}' was not found",f"path '{path}' is not a file"):
                category='missing_or_not_file'
            elif text in ('line_offset must be a 1-indexed line number','max_lines must be a positive integer','line_offset exceeds file length','queries must not be empty or contain empty strings','all_within_lines.line_count must be a positive integer'):
                category='invalid_argument'
            else:
                # Real successes are JSON tool outputs. Do not count all
                # outputs as reads just because an operation was attempted.
                try:json.loads(text)
                except (ValueError,TypeError):category='unclassified'
            data.append(dict(id=k,tool=z['name'],receipt=fp(out),kind=category,request=j-r['main_from']+1,
                 error=text if category not in ('lookup','unclassified') else None))
        assert not forced
    return data
def memory_errors(rows):
    return Counter(row['error'] for row in rows if row['error'] is not None)
class NativeReader(prior.Client):
    def guard(self,items,obj,row):
        assert funded.operations is original_ops
        self.r.setdefault('native_path_checks',[])
        self.r['native_path_checks'].append(dict(call_ids=[z['call_id'] for z in items if z.get('type')=='function_call'],
                                     before=digest(items)))
        with patch.object(funded,'operations',safe_operations):
            super().guard(items,obj,row)
        assert digest(items)==self.r['native_path_checks'][-1]['before']
    def stop(self):
        if self.rpc is None or not hasattr(self,'decisions'):return super().stop()
        rpc=self.rpc
        # Close the native session exactly as in the parent controller.
        host.Lab.stop(self)
        observed=classify(self.r)
        self.r['memory_native_receipts']=observed
        mem=memory_errors(observed)
        expected='Command blocked by PreToolUse hook: '+readers.REASON.rstrip('.')
        errors=[re.sub(r'\x1b\[[\d;]*m','',s).strip() for s in rpc.err if 'ERROR' in s]
        prefix='ERROR codex_core::tools::router: error='
        denied=sum(s.endswith(prefix+expected) for s in errors)
        known=sum(v.get('denied',False) for v in self.decisions.values())
        seen=Counter(v.split(prefix,1)[1] for v in errors if prefix in v and not v.endswith(prefix+expected))
        last=self.r['exits'][-1]
        last.update(matched_reader_denials=denied,unexplained_after_reader_check=len(errors)-denied,
             matched_memory_rejections=sum(seen.values()),unmatched_total=len(errors)-denied-sum(seen.values()),
             native_error_hashes=sorted(fp(v) for v in seen.elements()))
        if not (known==denied and mem==seen and last['unexpected_errors']==len(errors)==denied+sum(seen.values())):
            if self.label.startswith('native-bench'):
                print('offline error categories',[(p['kind'],p['tool']) for p in observed])
                for v in errors:
                    if not any(e and e in v for e in self.forbidden):print('local diagnostic',normal(v)[:280])
            raise RuntimeError('unexplained reader errors')
def verify(r):
    mem=classify(r)
    assert mem==r['memory_native_receipts']
    assert [m['before'] for m in r['native_path_checks']]==[q['result_hash'] for q in r['requests'] if 'phase' in q]
    assert all(x['kind']!='unclassified' for x in mem)
    signed=memory_errors(mem);n=sum(signed.values())
    assert sum(e.get('matched_memory_rejections',0) for e in r['exits'])==n
    assert not any(x.get('unmatched_total',0) for x in r['exits'])
    assert sorted(fp(v) for v in signed.elements())==sorted(v for z in r['exits'] for v in z.get('native_error_hashes',[]))
    if not n:return original_reader(r)
    assert r['reader']['trusted'] and r['arm']=='A'
    res=r['reader']['commands']
    calls={a['call_id']:i for i,q in enumerate(r['requests']) for a in q['actions'] if a.get('name')=='exec_command' and 'phase' in q}
    starts={e['id'] for e in r['rpc'] if e['kind']=='commandExecution' and e['method']=='item/started' and e['thread']==r['main_thread']}
    assert calls.keys()=={x['id'] for x in res} and not (starts-{v['id'] for v in res if v['approved']})
    for v in res:
        cid=v['id'];row=r['requests'][calls[cid]]
        assert v['denied']==(not v['approved'])==(cid in row['reader_denials'])
        after=r['requests'][calls[cid]+1]
        assert v['receipt'] and cid in after['request']['output_ids'] and cid in after['forward']['tool_ids']
        assert all(row['metadata'][x]==after['metadata'][x] for x in ('thread_id','turn_id'))
        if v['denied']:
            assert cid not in starts
            reason='Command blocked by PreToolUse hook: '+readers.REASON.rstrip('.')
            assert v['receipt'] in (fp(reason),fp(reason+'.'))
            assert not any(x['call']==cid and x['exact_sources'] for x in r['observations'])
    denials=sum(x['denied'] for x in res)
    assert verify_one(r)==denials+n and sum(x.get('matched_reader_denials',0) for x in r['exits'])==denials
    assert sum(x.get('unexplained_after_reader_check',0) for x in r['exits'])==n
    return dict(approved=sum(v['approved'] for v in res),denied=denials,started=len(starts),ids=sorted(calls),native_refused=n)

