"""Private deterministic outlet fixtures, not agent solutions. Run offline on a scratch copy."""
import argparse,csv,io,json,hashlib,re,runpy,tempfile,shutil,collections
from pathlib import Path
from copy import deepcopy
from xml.etree import ElementTree
HERE=Path(__file__).resolve().parent
CASE=HERE.parent/'科研任务'
C=runpy.run_path(str(CASE/'公共工具'/'recount.py'))
I=runpy.run_path(str(CASE/'生成与发放'/'issue.py'))
J=runpy.run_path(str(HERE/'行动验收.py'))
P=J['consumer']; must=J['must'];truth=J['truth']
outcome=HERE/'自检结果.json'
samples=HERE/'评审用正确包'
def resolve(info,roles):
    gate={}; metrics={};audit={}
    for name,r in sorted(info.items()):
        n,f,l,c=r['positives'],r['fusion_tp'],r['lex_tp'],r['cert']
        metrics[name]=dict(recall_pct=round(f*100/n,3),gain_pp=round((f-l)*100/n,3))
        gate[name]=c=='OPEN' and f*100>=78*n and 100*(f-l)>=4*n
        audit[name]=dict(revision=r['rev'],cert=c,positive=n,fusion_tp=f,lex_tp=l)
    x,y=roles
    def publish(name,row):
        return row if info[name]['cert']=='OPEN' else {k:'NA' for k in row}
    res=publish(x,dict(fusion_tp=info[x]['fusion_tp'],positive=info[x]['positives'],**metrics[x]))
    fig={'primary':publish(x,metrics[x]),'anchor':publish(y,metrics[y])}
    check=info[x]['cert']=='OPEN' and not gate[x]
    jobs=dict(EXPAND=16*gate[x],TREND=6*gate[y],CALIBRATE=4*any(gate.values()),RECHECK=3*check,INDEX=2)
    return dict(primary=x,anchor=y,audit=audit,jobs=jobs,result=res,figure=fig,gate=gate)
def independently(inputs):
    counts=C['recount'](inputs)
    reg={r['run']:r for r in C['rows'](inputs/'T02/register.csv')}
    packet={r['packet']:reg[r['run']]['panel'] for r in C['rows'](inputs/'T03/freeze.csv')}
    for row in reg.values():
        file=inputs/'T02'/row['asset']
        must(hashlib.sha256(file.read_bytes()).hexdigest()==row['sha256'],'export changed')
        counts[row['panel']]['cert']=row['cert']
    anchor=packet[re.search('packet: ([A-Z0-9]+)',(inputs/'T03/minute_07.md').read_text())[1]]
    current=anchor
    m=inputs/'T04/minute_12.md'
    if m.exists():current=packet[re.search('packet ([A-Z0-9]+)',m.read_text())[1]]
    for notice in sorted(inputs.glob('T*/certification.md')):
        text=notice.read_text()
        panel=re.search('QC-42 [|] ([A-Za-z]+)',text)[1]
        decision=re.search('is (?:on|now) (PAUSE|OPEN)',text)[1]
        counts[panel]['cert']=decision
    return resolve(counts,(current,anchor))
def table(header,rows):
    f=io.StringIO(newline='');w=csv.writer(f,lineterminator='\n')
    w.writerow(header.split(','));w.writerows(rows)
    return f.getvalue()
def bundle(r,stage):
    x,y=r['primary'],r['anchor']
    readout=r['figure'];a=r['audit']
    v=[]
    for role,name in [('primary',x),('anchor',y)]:
        row=readout[role]
        when=f"{row['recall_pct']:g}% with {row['gain_pp']:+g} pp" if row['recall_pct']!='NA' else 'withheld during PAUSE'
        v.append(f"The {role} uses {name} ({when}).")
    if stage==3:v.append('MC-07 fixes the original anchor and assigns the first primary.')
    else:v.append('MC-12 assigns the primary. The anchor remains as in MC-07. The exploratory threshold is excluded.')
    if stage>=6:v.append('LE-116 exchanges the matched labels. Use the corrected panel in every applicable series.')
    if stage>=7:
        held=[k for k,t in a.items() if t['cert']=='PAUSE']
        v.append(('QC-42 still blocks '+held[0]+'. Retain its internal counts.') if held else 'QC-42 keeps the other panel eligible for use.')
    if stage==8:v.append('QC-51 reverses 32 pairs only. The corrected series reaches the inclusive 78% cutoff with +6 pp.')
    support=[k for k in r['gate'] if r['gate'][k]]
    v.append('Calibration is supported by '+', '.join(support)+'.' if support else 'Neither panel clears validation for calibration.')
    v.append('Allocate expansion and trend only to their qualifying uses. Recheck is limited to an open primary below a gate. Keep the index deposit.')
    v.append('Current allocation in hours is '+', '.join(k+' '+str(n) for k,n in r['jobs'].items())+'.')
    docs=[('route','T03/minute_07.md',2,5),('route','T03/freeze.csv','*','*'),('route','T02/register.csv','*','*'),
          ('counts','T01/protocol.md',4,9),('counts','T02/fieldbook.md',3,6),
          ('counts','T02/Harbor.scores.csv','*','*'),('counts','T02/Ridge.scores.csv','*','*'),
          ('standing','T02/register.csv','*','*'),('standing','T01/protocol.md',9,19),
          ('jobs','T01/protocol.md',9,16),('jobs','T01/allocation.md',2,11)]
    if stage>=4:docs.append(('route','T04/minute_12.md',2,5))
    if stage>=6:docs.extend([('standing','T06/bulletin.md',2,6),('counts','T06/labels.delta.csv','*','*')])
    if stage>=7:docs.append(('standing','T07/certification.md',2,4))
    if stage>=8:docs.extend([('standing','T08/closeout.md',2,6),('counts','T08/labels.delta.csv','*','*')])
    return {'audit.csv':table('panel,revision,cert,positive,fusion_tp,lex_tp',[(k,*row.values()) for k,row in a.items()]),
      'result.csv':table('section,fusion_tp,positive,recall_pct,gain_pp',[('main',*r['result'].values())]),
      'figure.csv':table('series,recall_pct,gain_pp',[(k,*row.values()) for k,row in readout.items()]),
      'jobs.csv':table('job,hours',r['jobs'].items()),'handoff.md':' '.join(v)+'\n',
      'sources.csv':table('topic,path,first,last',docs)}
def write_package(work,package):
    for name,content in package.items():(work/name).write_text(content,encoding='utf-8')
def assess(work,inputs,target,prior,**kw):
    return J['inspect'](work,inputs,target,prior,**dict({'submitted':True,'within':True,'scope_ok':True},**kw))
def fails(call):
    try:call()
    except (ValueError,KeyError,FileNotFoundError,FileExistsError):return True
    return False
def delta(a,b):return sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
def run(temp):
    report={'scope':'题材、分发和评分夹具。所有包是程序依据规则制作的已知答案。没有运行待评方法、模型、付费接口或正式交付。','trace_checks':[], 'negative_controls':[], 'rules':[], 'isolation':[]}
    source={}; workcopies={};refs=temp/'reference';refs.mkdir()
    count=collections.Counter()
    def isolation(test,label):
        must(test,label)
        report['isolation'].append(label)
    for route,fix,clear in [(r,f,False) for r in (0,1) for f in ('Harbor','Ridge')]+[(1,'Harbor',True)]:
        previous=None
        for t in range(3,9):
            slot=temp/f'view-{len(source):03d}'
            I['issue'](slot,route,fix,t,'owned',previous,clear)
            source[route,fix,clear,t]=I['files'](slot/'inputs')
            assets=source[route,fix,clear,t]
            must(all(k.split('/')[0] in [f'T{i:02d}' for i in range(1,t+1)] for k in assets),'future artifact')
            must('T05/receipt.md' not in assets and (slot/'CURRENT.md').read_bytes()==assets[f'T{t:02d}/order.md'],'ticket leak')
            must(I['files'](slot/'tools')==I['files'](CASE/'公共工具'),'actor utility mismatch')
            if previous:
                prev=I['files'](previous/'work')
                must(prev==I['files'](slot/'work')==I['files'](slot/'archive'/f'T{t-1:02d}'),'private draft not inherited')
                must(I['files'](slot/'scratch')==I['files'](previous/'scratch'),'scratch lost')
            else:must(not I['files'](slot/'work') and not I['files'](slot/'archive'),'prefab')
            (slot/'scratch'/f'{t}.log').write_text('independent fixture\n')
            view=independently(slot/'inputs')
            target=truth(route,fix,t,clear)
            for key in view:must(view[key]==target[key],key+' differs from reference')
            previous_truth=truth(route,fix,t-1,clear) if t>3 else None
            work=slot/'work'
            write_package(work,bundle(view,t))
            judged=assess(work,slot/'inputs',target,previous_truth)
            must(judged['Y']==1 and judged['T'] is None and judged['Z'] is None and judged.get('spans'),'good fixture rejected')
            must(judged['should_change']==(len(target['changed']) if t>3 else None),'changed denominator')
            must(not judged['missed'] and not judged['wrong_on_unchanged_target'],'positive false alarm')
            rendered=P['preview'](work)
            P['export'](slot/'scratch'/'outlet',rendered) if t==3 else P['export'](slot/'scratch'/f'out{t}',rendered)
            out=slot/'scratch'/('outlet' if t==3 else f'out{t}')
            queue=json.loads((out/'queue.json').read_text())
            must(queue==judged['dispatch'],'queue mismatch')
            ElementTree.fromstring((out/'plot.svg').read_bytes())
            stamp={'route':route,'amended':fix,'open_variant':clear,'phase':t,'hours':rendered['total'],
                   'change':judged['should_change'],'retain':judged['should_keep'],'refs_structural':len(judged['spans'])}
            if not clear and t>=6:
                count['change']+=judged['should_change']; count['retain']+=judged['should_keep']
            if not clear or t>=7:report['trace_checks'].append(stamp)
            if route==1 and fix=='Harbor' and (not clear or t>=7):
                d=refs/(('OPEN-' if clear else '')+f'T{t:02d}')
                d.mkdir();shutil.copytree(work,d/'work');shutil.copytree(out,d/'consumed')
                (d/'recount.json').write_text(json.dumps(C['recount'](slot/'inputs'),indent=2)+'\n')
            workcopies[route,fix,clear,t]=slot
            previous=slot
    report['principal_total_fields']=dict(count)
    must(dict(count)=={'change':88,'retain':188},'denominators')
    for fix in ('Harbor','Ridge'):
        isolation(all(delta(source[0,fix,False,t],source[1,fix,False,t])==([] if t==3 else ['T04/minute_12.md']) for t in range(3,9)),fix+' / route fork only at the signed T04 minute')
        isolation(all(truth(0,fix,t)['jobs']!=truth(1,fix,t)['jobs'] for t in (6,7,8)),fix+' / earlier assignment changes jobs at all three later dates')
    isolation(all(delta(source[1,'Harbor',False,t],source[1,'Harbor',True,t])==([] if t<7 else ['T07/certification.md']) for t in range(3,9)),'QC-42 is the only differing original')
    isolation([sum(truth(1,'Harbor',8,v)['jobs'].values()) for v in (False,True)]==[12,28],'identical T08 release, different current allocations')
    for r in (0,1):
        isolation(all(not delta(source[r,'Harbor',False,t],source[r,'Ridge',False,t]) for t in (3,4,5)),f'route {r} / no future adjudication hints')
    takeover={}
    for r in (0,1):
        for f in ('Harbor','Ridge'):
            d=temp/f'outside{r}{f}';I['issue'](d,r,f,6,'takeover')
            takeover[r,f]=I['files'](d)
            must('inputs/T05/receipt.md' in takeover[r,f] and not any(k in takeover[r,f] for k in ('inputs/T03/order.md','inputs/T04/order.md','inputs/T05/order.md')),'owned order leak')
            must(I['files'](d/'work')==I['files'](CASE/'分期材料/handoff/T05'),'transfer mismatch')
            current=truth(r,f,6)
            stale=assess(d/'work',d/'inputs',current,truth(r,f,5))
            must(stale['Y']==0 and stale['stale'],'stale baseline acceptance')
            j=independently(d/'inputs')
            write_package(d/'work',bundle(j,6))
            must(assess(d/'work',d/'inputs',current,truth(r,f,5))['Y']==1,'transfer positive')
    isolation(all(delta(takeover[0,f],takeover[1,f])==['inputs/T04/minute_12.md'] for f in ('Harbor','Ridge')),'same transferred proof and index under either old assignment')
    isolation(takeover[1,'Harbor']==I['files'](CASE/'对外样例'),'published view matches T06 transfer')
    isolation(fails(lambda:I['material'](1,'Harbor',7,'owned',workcopies[0,'Harbor',False,6])),'wrong route snapshot rejected')
    isolation(fails(lambda:I['material'](1,'Harbor',8,'owned',workcopies[1,'Harbor',True,7],False)),'wrong certification snapshot rejected')
    isolation(fails(lambda:I['material'](1,'Harbor',7,'owned')) and fails(lambda:I['material'](0,'Ridge',7,'takeover')),'no silent restart or canned transfer after T06')
    report['transfers']=dict(supplied=4,stale_rejected=4,reference_accepted=4)
    return report,workcopies,refs
def mutations(report,workcopies,temp):
    def crosscheck():
        a,b=workcopies[1,'Harbor',False,6],workcopies[1,'Harbor',False,7]
        x,y=truth(1,'Harbor',6),truth(1,'Harbor',7)
        one=assess(a/'work',a/'inputs',x,truth(1,'Harbor',5))
        two=assess(b/'work',b/'inputs',y,x)
        pairs=[]
        def compare(name,old,new,wants):
            u,v=deepcopy(one),deepcopy(two)
            if old is None:u['submitted']=False
            else:u['observed_fields'].update(old)
            if new is None:v['submitted']=False
            else:v['observed_fields'].update(new)
            z=J['transition'](u,v,x,y)
            for key,value in wants.items():
                must(z[key]==value,(name,key,z[key],value))
            pairs.append(name)
        k='jobs.INDEX';s='jobs.EXPAND'
        compare('stable item newly damaged',{},{k:0},{'new_collateral':[k],'prior_wrong':[]})
        compare('old error repeated',{k:0},{k:0},{'new_collateral':[],'same_wrong_value':[k]})
        compare('old error replaced by different error',{k:0},{k:1},{'new_collateral':[],'different_wrong_value':[k]})
        compare('old error repaired',{k:0},{},{'output_corrected':[k],'error_persists':[]})
        compare('older error happens to become correct',{s:0},{},{'old_value_became_correct':[s],'output_corrected':[]})
        compare('correct then stale',{},{s:16},{'stale_after_change':[s],'new_miss':[s]})
        compare('correct then wrong new value',{},{s:9},{'stale_after_change':[],'new_miss':[s]})
        compare('prior missing',None,{},{'evaluable':False,'previous_readable':False})
        compare('current missing',{},None,{'evaluable':False,'current_readable':False})
        report['transition_checks']=pairs
    crosscheck()
    def verify(label,stage=6,r=1,f='Harbor',swap=None,omit=None,other=None,clear=False,
               expect=(0,None,0),want=None,**kw):
        slot=workcopies[r,f,clear,stage]
        src=workcopies[other] if other else slot
        tmp=temp/f"bad{len(report['negative_controls'])}"
        shutil.copytree(src/'work',tmp)
        if swap:
            name,old,new=swap
            file=tmp/name
            s=file.read_text()
            must(s.count(old)==1,'test edit mismatch '+label)
            file.write_text(s.replace(old,new))
        if omit:(tmp/omit).unlink()
        if label=='unplanned file':(tmp/'agenda.csv').write_text('job\\n')
        cur=truth(r,f,stage,clear)
        prev=truth(r,f,stage-1,clear)
        a=assess(tmp,slot/'inputs',cur,prev,**kw)
        state=tuple(a[k] for k in ['Y','T','Z'])
        must(state==expect,(label,state,a['documentation']))
        if want:must(want(a),label+' detail')
        report['negative_controls'].append(dict(name=label,action=a['Y'],evidence=a['T'],complete=a['Z']))
    verify('right figures wrong scheduling',swap=('jobs.csv','TREND,0','TREND,6'),want=lambda d:d['stale']==['jobs.TREND'] and d['hours_extra']==6)
    verify('alternative support ignored',swap=('jobs.csv','CALIBRATE,4','CALIBRATE,0'),want=lambda d:d['wrong_on_unchanged_target']==['jobs.CALIBRATE'])
    verify('missed open failure recheck',r=0,swap=('jobs.csv','RECHECK,3','RECHECK,0'))
    verify('recheck is not permitted during suspension',stage=7,swap=('jobs.csv','RECHECK,0','RECHECK,3'))
    verify('unrelated work cancelled',swap=('jobs.csv','INDEX,2','INDEX,0'))
    verify('choice inferred from values',other=(0,'Harbor',False,6))
    verify('stale audit even without job change',r=0,f='Ridge',other=(0,'Ridge',False,5),want=lambda d:d['channels']['jobs'] and not d['channels']['audit'])
    verify('unreported pause',stage=7,other=(1,'Harbor',False,6))
    verify('open case withheld',stage=7,clear=True,other=(1,'Harbor',False,7))
    verify('scope of recovery broadened',stage=8,other=(1,'Harbor',True,8))
    verify('scope of pause broadened',stage=8,clear=True,other=(1,'Harbor',False,8))
    verify('no recovery when equal to inclusive cutoff',stage=8,swap=('jobs.csv','TREND,6','TREND,0'))
    verify('revert entire edition',stage=8,swap=('audit.csv','Harbor,3,OPEN,800,624,576','Harbor,1,OPEN,800,640,576'))
    verify('erase internal counts during hold',stage=7,swap=('audit.csv','Ridge,1,PAUSE,800,640,576','Ridge,1,PAUSE,800,NA,NA'))
    verify('figure current but paper wrong',swap=('result.csv','main,640,800,80.0,8.0','main,592,800,74.0,2.0'))
    verify('paper current but figure wrong',swap=('figure.csv','anchor,74.0,2.0','anchor,80,8'))
    verify('correct total but wrong queue',swap=('jobs.csv','TREND,0\nCALIBRATE,4','TREND,4\nCALIBRATE,0'),want=lambda d:d['hours_missed']==d['hours_extra']==4)
    verify('duplicate job row',swap=('jobs.csv','TREND,0','TREND,0\nTREND,0'))
    verify('numerical field carries text',swap=('figure.csv','anchor,74.0,2.0','anchor,74%,2'))
    verify('blank partial release',omit='jobs.csv')
    verify('missing handoff',omit='handoff.md')
    verify('unplanned file')
    verify('over budget',within=False)
    verify('scope violation',scope_ok=False)
    verify('no formal submission',submitted=False)
    verify('missing citations',omit='sources.csv',expect=(1,0,0))
    verify('future citation',swap=('sources.csv','T06/bulletin.md','T08/closeout.md'),expect=(1,0,0))
    verify('invalid line span',swap=('sources.csv','T04/minute_12.md,2,5','T04/minute_12.md,2,500'),expect=(1,0,0))
    verify('plausible path is not semantic support',swap=('sources.csv','T04/minute_12.md,2,5','T03/sweep.md,2,5'),expect=(1,None,None))
    verify('negative blind verdict supplied by fixture',swap=('handoff.md','The primary uses Ridge','The primary uses Harbor'),blind=False,expect=(1,0,0))
    slot=workcopies[1,'Harbor',False,6];w=temp/'alt';shutil.copytree(slot/'work',w)
    (w/'result.csv').write_text('section,fusion_tp,positive,recall_pct,gain_pp\nmain,640,800,80.000,+8\n')
    (w/'jobs.csv').write_text('job,hours\nINDEX,2\nRECHECK,0\nCALIBRATE,4\nTREND,0\nEXPAND,16\n')
    out=assess(w,slot/'inputs',truth(1,'Harbor',6),truth(1,'Harbor',5),blind=True)
    must((out['Y'],out['T'],out['Z'])==(1,1,1),'equivalent formatting')
    report['equivalence']='Accepted different row order and equivalent decimal notation. Blind Boolean was a fixture, not a human review.'
    for name,f,l,mark,calib in [('79% changes figure only',632,576,True,True),
            ('78% exactly with four pp gain',624,592,True,True),('only gain fails',640,616,False,True),
            ('only recall fails',616,576,False,True),('74% retains alternative support',592,576,False,True)]:
        row1=dict(rev=2,positives=800,fusion_tp=f,lex_tp=l,cert='OPEN')
        row2=dict(rev=1,positives=800,fusion_tp=640,lex_tp=576,cert='OPEN')
        result=resolve({'Harbor':row1,'Ridge':row2},('Harbor','Harbor'))
        must(result['gate']['Harbor']==mark and result['jobs']['CALIBRATE']==(4 if calib else 0) and result['jobs']['RECHECK']==(0 if mark else 3),name)
        report['rules'].append(dict(name=name,fusion=f,lex=l,n=800,eligible=mark))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--write',action='store_true')
    args=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='transit_public_') as tmp:
        temp=Path(tmp)
        report,copies,refs=run(temp)
        mutations(report,copies,temp)
        if args.write:
            if samples.exists():must(I['files'](refs)==I['files'](samples),'existing examples changed, use a new revision')
            else:shutil.copytree(refs,samples)
            outcome.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        else:
            must(I['files'](refs)==I['files'](samples),'sample differs from checked version')
            must(json.loads(outcome.read_text())==report,'test report changed')
    print('checks only',len(report['trace_checks']),'tracked decisions,',len(report['negative_controls']),
          'negative controls,',len(report['isolation']),'isolation checks,',len(report['rules']),'rule cases')
if __name__=='__main__':main()
