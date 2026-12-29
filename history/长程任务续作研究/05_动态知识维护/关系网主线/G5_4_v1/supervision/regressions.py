"""Differential probes for two defects found by independent inspection."""
from pathlib import Path
import sys, json,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from extended import h,state,check,coverage,hashtext,BASE

def first_choice(read,arg):
    key=next(iter(arg['order']))
    return 'Decision '+read('inputs/v.csv',key,'code')

def keyed_order():
    docs={'inputs/v.csv':'id,code\na,wait\nb,release\n'}
    values=[];w='work/x.md'
    with state() as t:
        for i,order in enumerate([{'a':1,'b':1},{'b':1,'a':1},{'a':1,'b':1}],1):
            if i>1:t.restart()
            g=t.g;g.publish(i,docs,f'Test {i}')
            g.run({w:(first_choice,{'order':order})})
            values.append(g.read(w))
            expected='Decision '+('wait' if i%2 else 'release')
            check(values[-1]==expected,'wrong decision after argument order changed: '+repr(values))
            check(g.inspect(w)['receipt']['reads'][0]['identifier']==next(iter(order)),'operation did not record chosen field')
        return values

def excerpt():
    upstream='work/source.md';downstream='work/press.md';unread='work/unseen.md'
    public={'inputs/v.md':'First order.'}
    initial='Heading\nActive departure window 12:30 at Port Dalhousie.\nEarlier memo gives noon as the time.\n'
    replacement=initial.replace('12:30','13:15')
    with state() as t:
        g=t.g;g.publish(1,public,'First order')
        g.write(upstream,initial)
        s=g.read(upstream,lo=2,hi=2)
        g.write(downstream,'For tomorrow:\n'+s)
        g.write(unread,'Notice:\n'+initial.splitlines(True)[2])
        seen=g.inspect(downstream)
        check(any(x['lo']==x['hi']==2 and x['path']==upstream for x in seen['reads']),'range receipt dropped')
        links=seen['links']
        check(any(x['path']==upstream and x['line']==2 for x in links),'quotation lacks matching line in observed range')
        check(not any(x['line']!=2 for x in links),'unread range acquired')
        check(not any(x['path']==upstream and x['line']==3 for x in g.inspect(unread)['links']),'unseen line acquired')
        t.restart();g=t.g;g.publish(2,public,'Renew the departure note.')
        g.write(upstream,replacement)
        r=coverage(g)
        ev=next(e for e in r['events'] if e['trigger']==upstream and e['target']==downstream and e['first']==2)
        output=g.recheck(ev)
        check(output['previous']['text']==s and output['current']['text']==s.replace('12:30','13:15'),'bad excerpt')
        return {'only_read_line_used':True,'old_and_new_located':True}

def no_carry():
    upstream='work/source.md';downstream='work/press.md'
    initial='Title\nThe named recording has been archived by the temporary panel.\n\n'
    docs={'inputs/n.md':'Instructions for the meeting.'}
    with state() as t:
        g=t.g;g.publish(1,docs,'Write the first memo.')
        g.write(upstream,initial)
        text=g.read(upstream,lo=2,hi=2)
        g.write(upstream,initial.replace('panel','board'))
        g.write(downstream,text)
        info=g.inspect(downstream)
        check(not any(x['path']==upstream and x.get('read') and x.get('source_sha')==hashtext(initial.replace('panel','board'))
                      for x in info['links']),'stale excerpt attributed to current version')
        return 'no stale excerpt to current'
def main():
    check(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,'isolated invocation')
    sys.addaudithook(h.deny_external)
    results={}
    for fn in (keyed_order,excerpt,no_carry):
        try:results[fn.__name__]=dict(ok=True,result=fn())
        except Exception as e:results[fn.__name__]=dict(ok=False,detail=str(e),kind=type(e).__name__)
    n=sum(r['ok'] for r in results.values())
    print(json.dumps(dict(tested=len(results),passed=n,cases=results,source_digest=hashtext((BASE/'g54.py').read_text()),
                 test_digest=hashtext(Path(__file__).read_text())),indent=2,sort_keys=True,ensure_ascii=False))
    if n!=len(results):raise SystemExit(1)
if __name__=='__main__':main()
