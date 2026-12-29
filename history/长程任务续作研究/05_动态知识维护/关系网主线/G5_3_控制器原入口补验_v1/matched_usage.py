"""Reproduce the two separate historical ledgers with archived usage and the old cross-book cap.
No new response is inferred for D13. Its receipt stays purely synthetic.
"""
import ast, sys, json, tempfile
from pathlib import Path
from types import SimpleNamespace
if not (__debug__ and sys.flags.isolated and sys.dont_write_bytecode):raise SystemExit('Use -I -B')
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from verify_bridge import (function,old,sha,check,PRIOR,FEE,PROFILE,listed,hd,fragment,patches,
                           replay53,Exercise,encode,Context,source_gate)
def transplant(arm,trial,earlier):
    src=PRIOR/'recovery/drive.py'
    assert sha(src)=='1cd47d976d489458ecefa9c1e83843bab1e33e5ec79fc1604001eb54d7c4c672'
    program=ast.parse(src.read_bytes()).body
    funcs=[function(program,n) for n in ('accumulated','fence','cap_checked')]
    old3=PRIOR/'suppl/pair03/budget.jsonl'
    sub=dict(oldcap=trial.step.__globals__['cap'],listed=listed,sha=sha,check=check,fee=trial.fee,
             prior=SimpleNamespace(EXPECTED=old.EXPECTED,BALANCE=old.BALANCE),
             AUTH=dict(previous_ledger='88072bc74539d260655fe14af70bbb38be5a98b80db464c821f834a9407820ec'),
             OLD3=old3)
    exec(compile(ast.Module(body=funcs,type_ignores=[]),'<account guards>','exec'),sub)
    frozen={p:sha(p) for p in earlier}
    def cap(a,i,ledger,b):
        assert a==arm and ledger==trial.path==trial.fee.LOG
        sub['cap_checked'](a,i,ledger,b,frozen)
    trial.step.__globals__['cap']=cap
    return lambda:sub['accumulated']([old3,*earlier,trial.path])
def accounting(temp,dry,docs):
    books=[];received=[];matches=0;before=None
    for a in 'AD':
        rows=docs[a]['requests'][docs[a]['main_from']:]
        history=listed(PRIOR/('recovery/live/run'+a+'1/budget.jsonl'))
        assert len(history)==24 and all(x['arm']==a for x in history)
        usage={(a,i):r['usage'] for i,r in enumerate(rows) if 'usage' in r}
        assert len(usage)==12
        trial=Exercise(dry,temp/a,usage)
        aggregate=transplant(a,trial,books)
        for i,row in enumerate(rows):
            buf=encode(replay53.synthesize(a,row))
            if (a,i)==('D',12):
                before=aggregate()
                assert before['total']==161980350 and before['counts']==dict(A=13,D=12)
                assert before['unknown']==0 and len(buf)==190174 and (a,i) not in usage
            n=usage[(a,i)]['input_tokens'] if (a,i) in usage else 10000
            trial.call(a,i,buf,lambda b:Context(hd(b),n,262144))
            if (a,i) in usage:
                r,s=listed(trial.path)[-2:]
                u,v=history[2*i:2*i+2]
                for x,y,keys in [(r,u,['arm','index','event','id','max','bytes']),
                                 (s,v,['arm','index','event','id','charge','usage'])]:
                    assert all(x[k]==y[k] for k in keys)
                matches+=1
        books.append(trial.path)
        received.extend(trial.received)
    assert matches==24 and len(received)==25 and before
    return dict(arms_separate=True,matched_24=matches,simulated_receipts=len(received),
                before_d13=before,known_reserve_nanoUSD=listed(books[-1])[-2]['max'],
                d13_only_fixture=True,original_d13_no_charge=True,actual_new_api_calls=0)
def main():
    initial=source_gate()
    replay53.verify_sources()
    docs,archive=replay53.archive()
    dry=fragment(patches({n:(PRIOR/n).read_text() for n in (FEE,PROFILE)}))
    with tempfile.TemporaryDirectory(prefix='usage53_') as d:
        result=accounting(Path(d).resolve(),dry,docs)
    assert not Path(d).exists() and source_gate()==initial and archive==replay53.archive()[1]
    out=HERE/'usage_check.json'
    if sys.argv[1:]==['--record']:
        with out.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    else:
        assert not sys.argv[1:] and result==json.loads(out.read_text())
    print(json.dumps(result))
if __name__=='__main__':main()

