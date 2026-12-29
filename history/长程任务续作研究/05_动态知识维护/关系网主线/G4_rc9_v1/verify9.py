"""Read-only local acceptance. Never enter the live branch, never request an inference."""
import contextlib,io,unittest,subprocess,sys
from pathlib import Path
from revision9 import *
from shared_s import pin
from diagnostics9 import run
from replay9 import collect,audit
from controls9 import check
from check9 import examine

def summary():
    a=read(HERE/'replay.json')
    result=dict(task=pin(S/'archive/brief.json'),gate=pin(HERE/'01_验收约定.md'),integration={},reviews={},checks=run())
    prior=set();observed=set()
    for t in (2,6):
        base=HERE/'sol'/tag(t)
        raw=read(base/'extract.json')
        packet=read(base/'opening.json')['materials']
        with contextlib.redirect_stdout(io.StringIO()):
            original=examine(t)
        recorded=read(base/'check.json')
        require(original.items()<=recorded.items(),'case drift')
        z,area,_=desk(t)
        for f in sorted((base/'calls').glob('*/request.json')):
            require(z.words in read(f)['messages'][0]['content'],'commission drift')
            u=read(f.parent/'usage.json')
            require(u['thread'] not in prior,'duplicate thread')
            prior.add(u['thread'])
        observed.add(t)
        initial,d=historical(t)
        flow=Pipeline(GuardedGraph9.restore(initial.snapshot()),d)
        p=flow.prepare(z)
        require(p==read(base/'plan.json'),'route drift')
        x,y=flow.apply(z,raw['changes'],p,raw['partial'])
        require(y['tokens']<=OPEN,'final capacity')
        orig=packet['shown']
        # Track which actual raw physical lines might have been displaced in the revised packet.
        def lines(shown):
            return {(i,n) for i,seq in shown.items() for n in
                    (range(1,len(z.db[i]['body'].splitlines())+1) if seq is None else seq)
                    if re.search(r'\w',z.db[i]['body'].splitlines()[n-1])}
        before,after=lines(orig),lines(y['shown'])
        require(not y['partial_tables'],'incomplete table')
        result['integration'][str(t)]=dict(rc9=original,rc9_r1_offline=dict(volume=y['tokens'],added=y['added'],
            flagged=y['old_use_review'],displaced=sorted(before-after),lost_keys=sorted(set(packet['keys'])-set(y['keys'])),
            risk=y['coverage_risk'],read=sorted(after-before),remaining=x['unverified'],digest=sha(y['packet'])),
            annotations={f.name:pin(f) for f in sorted(base.glob('*.md'))},
            ask=any(op.upper().startswith('ASK ') for e in read(base/'result.json')['log'] for op in e['ops']))
        require(len(result['integration'][str(t)]['annotations'])==4,'missing review')
    require(len(prior)==10 and observed=={2,6},'case count')
    for t in (3,4,5):
        g,_=historical(t);z=desk(t)[0]
        decisions=read(HERE/'rulings.json')[str(t)]
        k=decisions[0]['key']
        safe=GuardedGraph9.restore(g.snapshot())
        intake(z,safe,*accepted(t))
        intake(z,g,*accepted(t),decisions)
        result['reviews'][str(t)]=dict(k=k,pre=safe.table[k]['state'],post=g.table[k]['state'])
    return result

def verify():
    require(__debug__,'assertions disabled')
    seal=HERE/'SHA256SUMS'
    if seal.exists():
        listed={name:h for h,name in [x.split('  ',1) for x in seal.read_text().splitlines()]}
        files={str(p.relative_to(HERE)):pin(p) for p in HERE.rglob('*') if p.is_file() and p!=seal and p.name!='.DS_Store' and '__pycache__' not in p.parts}
        require(files==listed,'rc9 seal')
        print('rc9 seal',len(files))
    require(pin(HERE/'01_验收约定.md')==(HERE/'gate.sha256').read_text().split()[0],'protocol')
    for k,v in read(S.parent/'登记快照_v10.json')['核对'].items():
        require(pin(S.parent/k)==v,'version '+k)
    for parent in [S,S.parent/'G4_rc8_v1',S.parent/'G4_rc8_环境补查_v1']:
        pairs=[s.split('  ',1) for s in (parent/'SHA256SUMS').read_text().splitlines()]
        require(all(pin(parent/n)==h for h,n in pairs),'prior drift')
        print(parent.name,len(pairs))
    require(fmt(check())==fmt(read(HERE/'controls.json')),'control drift')
    require(fmt(audit(*collect()))==fmt(read(HERE/'replay.json')),'replay drift')
    require(fmt(summary())==fmt(read(HERE/'验收结果.json')),'result drift')
    suite=unittest.defaultTestLoader.discover(str(HERE),pattern='test_*.py')
    report=unittest.TextTestRunner().run(suite)
    require(report.wasSuccessful() and report.testsRun>=52 and not report.skipped,'regression')
    print('PASS: source and task identity, controls, two development cases, 10 distinct receipts, offline revisions and tests. No claim of efficacy.')
if __name__=='__main__':verify()
