"""Keep primary votes, adjudication and unblinding separate. No calls or label repair."""
from blind_s import *
from collections import Counter
def ballot(i,require=True):
    store=outdir(i);index=read(store/'public/index.json')
    votes={};files=[]
    for role in ('V','A'):
        votes[role]={}
        for who in ['one','two']:
            f=store/(role+'_'+who+'.json')
            if not f.exists() and not require:continue
            d=read(f);files.append(f)
            assert sorted(d)==index[role],(f,d.keys(),index[role])
            for alias,e in d.items():
                b=read(store/'public'/role/(alias+'.json'))
                assert e['stage']==b['stage'] and type(e['pass'])==bool,(alias,e)
                assert all(isinstance(e[k],list) for k in ['miss','harm'])
                assert len(e['why'])>5 and (e['pass'] or e['miss'] or e['harm'])
                if role=='A' and b['stage']=='T6':assert type(e['F'])==bool
            votes[role][who]=d
    return votes,files
def public_summary(i):
    votes,_=ballot(i,False)
    for role,v in votes.items():
        keys=sorted({k for things in v.values() for k in things})
        for k in keys:
            rows=[r[k] for r in v.values()]
            print(role,k,rows[0]['stage'],[(int(x['pass']),x.get('F','-')) for x in rows])
            if any(x['miss'] or x['harm'] for x in rows):
                for x in rows:print(x['miss'],x['harm'],x['why'][:270])
def adjudicate(i):
    store=outdir(i)
    votes,fs=ballot(i)
    ruling=read(store/'final_blind.json')
    count=Counter()
    for role,v in votes.items():
        assert sorted(ruling[role])==sorted(v['one'])
        for k,line in ruling[role].items():
            assert type(line['pass'])==bool and line['stage']==v['one'][k]['stage'] and line['why'].strip()
            assert all(isinstance(line[s],list) for s in ['miss','harm'])
            if role=='A' and line['stage']=='T6':assert type(line['F'])==bool
            count[role+' agreement']+=int(v['one'][k]['pass']==v['two'][k]['pass'])
            count[role+' total']+=1
    wanted=fs+[store/'final_blind.json',store/'ruling.md',gates(i*2).with_suffix('.md'),lockname(i*2)]
    wanted+=list(sorted((store/'public').rglob('*.json')))
    stamp=dict(files=hashes(wanted),agreement=count)
    check(store/'blind_lock.json',stamp,True)
    print('votes frozen',dict(count))
def match(i,live):
    store=outdir(i);after=read(store/'blind_lock.json')
    assert hashes([P/k for k in after['files']])==after['files']
    blind(2*i)
    scores=read(store/'final_blind.json')
    report={tag(j):{m:{} for m in ARMS} for j in (2*i-1,2*i)}
    for lab,items in read(store/'map.json').items():
        for j,m,role in items:
            row=scores[role][lab]
            assert row['stage']==tag(j)
            report[tag(j)][m][role]=dict(alias=lab,**row)
    for period,arms in report.items():
        t=int(period[1:])
        for m,s in arms.items():
            assert set(s)=={'V','A'}
            r=table(t,m);b=r['model']
            s.update(status=r['status'],cost=r['spend'],initial=read(stage(t)/m/'handoff.json')['initial_tokens'],
                     receipt=pin(stage(t)/m/'result.json'),extract=sum(x['input']+x['output'] for x in b if x['role']=='extract'))
            print(period,m,'V',int(s['V']['pass']),'A',int(s['A']['pass']),'F',s['A'].get('F','-'),s['cost'],s['extract'])
    check(store/'comparison.json',report,live)
    return report
if __name__=='__main__':
    op=sys.argv[1];i=int(sys.argv[2])
    if op=='view':public_summary(i)
    elif op=='lock':adjudicate(i)
    elif op in ('open','check'):match(i,op=='open')
    else:raise ValueError(op)

