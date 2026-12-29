"""Isolated composition of the sealed modules for the pre-authorized pair02.
No use of an evaluation module in the client path. The witness is passive.
"""
from pathlib import Path
import sys,os,json,hashlib,contextlib,re
H=Path(__file__).resolve().parents[1]
OLD=H.parent/'G5_2_v1'
E=H/'evidence'
sys.path[:0]=[str(H/'r2'),str(H/'lab'),str(H),str(H/'repair')]
import runtime52 as rt
rt.configure_offline()
import controlled as c, business, host, readers, joint, check_transport, entry
from batch import freeze,sha
from host import check,js,digest,normal,hashb
from copy import deepcopy
def get(p):return json.loads(p.read_bytes())
def write(p,v):
    with p.open('x') as f:json.dump(v,f,ensure_ascii=False,indent=1);f.write('\n')
def inheritance():
    assert business.attach is rt.attach and rt.channel.attach is rt.attach
    assert sha(OLD.parent/'登记快照_v24.json')=='7385874cd8c705a98d6baf2362c39d4b02437ff5c9150b7f2ae9f0f605f042be'
    assert sha(OLD/'SHA256SUMS')==get(OLD.parent/'登记快照_v24.json')['核对']['G5_2_v1/SHA256SUMS']
    old={name:h for h,name in (line.split('  ',1) for line in (OLD/'SHA256SUMS').read_text().splitlines())}
    for path in [*H.glob('*.py'),*(s for d in ['build','lab','repair','tests','r2'] for s in (H/d).glob('*') if s.is_file())]:
        if path.name in ('build.json','.DS_Store'):continue
        assert sha(path)==old[path.relative_to(H).as_posix()],path.name
    pins=get(OLD/'proof/07/final3_r2.json')['pins']
    assert {k:v for k,v in entry.code().items() if k!='build/build.json'}=={k:v for k,v in pins.items() if k!='build/build.json'}
    assert all(sha(H/k)==old[k] for k in ['02_接入与计费约定.md','02a_中断处理与补充约定.md','proof/04/pair01/A.json','proof/06/first.jsonl'])
    for file in ('task.py','grade.py'):
        path='../G5_1_Codex真实采纳_v3/'+file
        assert sha(H/path)==next(row.split('  ',1)[0] for row in (OLD/'proof/06/paid-freeze.sha256').read_text().splitlines() if row.endswith('  '+path))
    return len(pins)
def verify_rebuilt():
    a,b=get(OLD/'build/build.json'),get(E/'new_build.json')
    assert {k:v for k,v in b.items() if k!='binaries'}=={k:v for k,v in a.items() if k!='binaries'}
    for k in ['research','original']:
        assert b['binaries'][k]['signature_verified'] and b['binaries'][k]['bytes']>0
    assert sha(H/'build/build.json')==sha(E/'new_build.json')
    return {'r2_pinned':inheritance(),'verified_archives':b['dep_archive_count'],'changed':sorted(b['changed']),
            'matching_sources':b['files'],'new_binary_pins':{k:v['sha256'] for k,v in b['binaries'].items()}}
def prebuild():
    n=inheritance()
    assert get(H/'build/build.json')==get(OLD/'build/build.json')
    a,b=get(OLD/'build/build.json'),get(E/'new_build.json')
    assert {k:v for k,v in b.items() if k!='binaries'}=={k:v for k,v in a.items() if k!='binaries'}
    (H/'build/build.json').write_bytes((E/'new_build.json').read_bytes())
    report=verify_rebuilt()
    write(E/'build_check.json',report)
    print('Pinned input, rebuilt clients verified',n,report['matching_sources'])
def filtered(v,lab):
    txt=js(v)
    if len(txt)>130000 or any(x and x in txt for x in lab.forbidden) or re.search(r'(?i)sk-[A-Za-z0-9_.-]{16,}|/g52key_|/g52build_|CODEX_LAB_|encrypted_content',txt):
        return {'withheld':hashb(txt.encode())}
    return deepcopy(v)
def observe(o,lab):
    stamps=[]
    for x in o.get('input',[]):
        if x.get('type')!='function_call_output':continue
        key=x['call_id']
        if key in lab.supp_seen:continue
        lab.supp_seen.add(key)
        stamps.append({'id':key,'output':filtered(x['output'],lab),'norm_hash':hashb(normal(js(x)).encode()),'output_hash':digest(x['output'])})
    return stamps
class Witness(readers.ReadOnlyLab):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        self.supp_seen=set()
        self.r['supplement']={'version':rt.VERSION,'passive':True,'controller_label':self.label}
    def guard(self,items,obj,row):
        # Observe public actions only. No hidden reasoning or original prompt logging.
        begin=digest(items)
        observed=dict(calls=[],public_messages=[])
        for item in items:
            if item.get('type')=='function_call':
                v={k:item[k] for k in ('name','namespace','call_id','arguments') if k in item}
                observed['calls'].append(filtered(v,self))
            if item.get('type')=='message' and item.get('role')=='assistant':
                observed['public_messages']+=[filtered(z['text'],self) for z in item.get('content',[]) if z.get('type')=='output_text']
        row['visible_output']=observed
        super().guard(items,obj,row)
        assert begin==digest(items)
        row['witness_items_hash']=begin
original_transport=c.transport
def evidence_transport(directory):
    original=original_transport(directory)
    def invoke(l,o,m,row):
        assert type(l) is Witness and ((type(l.operator) is rt.LinkedChannel) if l.d else (l.operator is None))
        assert l.b.exe!=l.stage/l.variant and l.r['isolation']['deny_user_read']
        row['first_receipts']=observe(o,l)
        before=digest(o)
        try:
            result=original(l,o,m,row)
            assert before==digest(o)
            row['witness_input_hash']=before
            return result
        finally:
            if isinstance(l.r.get('supplement'),dict):
                l.r['supplement']['running_channel']=type(l.operator).__name__ if l.d else 'native'
    return invoke
def install():
    assert c.transport is original_transport and c.ReadOnlyLab is readers.ReadOnlyLab
    c.ReadOnlyLab=Witness
    c.transport=evidence_transport
def controls(stage):
    assert not c.PAIR.exists() and c.fee.LOG.read_bytes()==c.PREV.read_bytes()
    pins=entry.code()
    for arm in 'AD':
        r=readers.probe(stage,arm)
        dst=c.H/'readers2'
        dst.mkdir(exist_ok=True)
        write(dst/(arm+'.json'),r)
        vr=joint.verify_reader(get(dst/(arm+'.json')))
        assert vr['denied']==2 and vr['approved']==vr['started']==3
        print(arm,'reader OK',flush=True)
    joint.main(stage,'integration4')
    install()
    # Original controller's billing test stubs the remote response and makes
    # contact with no service. The full same pair of foreground witnesses is used.
    prior=c.operate
    def roundtrip(l,track,policy,*,paid=False):
        r=prior(l,track,policy,paid=paid)
        assert r['supplement']['running_channel']==('LinkedChannel' if l.d else 'native')
        assert r['supplement']['version']==rt.VERSION
        rows=r['requests'][r['main_from']:]
        assert all(q['witness_items_hash']==q['result_hash'] for q in rows)
        for a,b in zip(rows,rows[1:]):
            assert {x['call_id'] for x in a['visible_output']['calls']}=={x['id'] for x in b['first_receipts']}
            assert all(x['norm_hash'] in [i['norm_hash'] for i in b['request']['items']] for x in b['first_receipts'])
        write(E/('replay_'+l.arm+'.json'),r)
        return r
    c.operate=roundtrip
    try:check_transport.main(stage,'mock2')
    finally:c.operate=prior
    assert c.fee.LOG.read_bytes()==c.PREV.read_bytes() and pins==entry.code()
    write(E/'control_pins.json',pins)
def gates():
    assert verify_rebuilt()==get(E/'build_check.json')
    pins=entry.code()
    assert get(H/'proof/07/qual6_r2.json')==get(H/'proof/07/qual6_closed.json')==dict(mode='batch',pins=pins)
    assert get(E/'control_pins.json')==pins
    assert get(c.H/'mock2.json')['actual_ledger_unchanged']
    for k in 'AD':
        r=get(E/f'replay_{k}.json')
        assert r['supplement']['version']==rt.VERSION
        assert r['submitted_all'] and r['cleanup'] and r['reader']['trusted']
        assert not (r['failures'] or r.get('stopped'))
        assert r['supplement']['running_channel']==('LinkedChannel' if k=='D' else 'native')
    c.gate()
def seal_paid():
    assert __debug__ and not c.PAIR.exists() and c.fee.LOG.read_bytes()==c.PREV.read_bytes()
    assert not (c.H/'authorized.json').exists() and not (c.H/'paid-freeze.sha256').exists()
    write(c.H/'authorized.json',dict(approved=True,one_pair='pair02',earlier_retained=True,maximum_nanoUSD=c.fee.CAP,model=c.MODEL,effort='medium'))
    docs=['01_补验事前判据.md','02_接入与计费约定.md','02a_中断处理与补充约定.md','../G5_1_Codex真实采纳_v3/task.py','../G5_1_Codex真实采纳_v3/grade.py','../登记快照_v24.json']
    names=set(docs)|set(entry.code())|{'repair/check_transport.py','checks/paired.py','checks/observe.py','checks/test_witness.py','proof/04/check_meter.py','independent/nl_review_final.json','proof/04/pair01/A.json'}
    for sub in ['proof/03','proof/06','proof/07','evidence']:
        names.update(p.relative_to(H).as_posix() for p in (H/sub).rglob('*') if p.is_file() and p.name!='.DS_Store')
    with (c.H/'paid-freeze.sha256').open('x') as f:
        for k in sorted(names):f.write(sha(H/k)+'  '+k+'\n')
    gates()
    print('new frozen inputs',len(names),sha(c.H/'paid-freeze.sha256'))
def live(stage,dirpath):
    assert os.environ.get('SSL_CERT_FILE')=='/etc/ssl/cert.pem'
    assert __debug__ and not c.PAIR.exists() and c.fee.LOG.read_bytes()==c.PREV.read_bytes()
    assert sys.flags.isolated and sys.dont_write_bytecode
    assert not any(k in sys.modules for k in ('grade','analyze52','decision'))
    assert not os.getenv('OPENAI_API_KEY')
    assert re.fullmatch(r'/private/tmp/g52build_[A-Za-z0-9]{8}',stage)
    assert re.fullmatch(r'/private/tmp/g52key_[A-Za-z0-9]{8}',dirpath)
    gates()
    install()
    ok=c.run(stage,Path(dirpath))
    assert all(sha(H/line.split('  ',1)[1])==line.split('  ',1)[0] for line in (c.H/'paid-freeze.sha256').read_text().splitlines())
    print('supplement stopped' if not ok else 'paired streams closed',flush=True)
    return 0 if ok else 2
if __name__=='__main__':
    if not __debug__:raise SystemExit(2)
    os.umask(0o077)
    mode,*args=sys.argv[1:]
    if mode=='build':prebuild()
    elif mode=='offline':controls(*args)
    elif mode=='seal':seal_paid()
    elif mode=='live':raise SystemExit(live(*args))
    elif mode=='confirm':print(inheritance())
    else:raise ValueError('expected explicit phase')

