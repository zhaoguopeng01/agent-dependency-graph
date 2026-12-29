"""Extend each rc7.r1 parent in memory. No answers, adjudications or new extraction."""
from pathlib import Path
import sys,json
from codec8 import ROOT,pack,unpack,sha,fmt
sys.path.insert(0,str(ROOT.parent/'G4_rc7_v1'))
import revise7 as parent
from open_text.receipts8 import inspect_delivery
def prepare(k):
    d,g=parent.prior(k)
    x,_=parent.infer(d,parent.archive(k),g)
    v=d['input'];plan=x['plan']
    area='impact7/'+parent.sha(parent.fmt(plan))[:18]
    version='handoff8/'+sha(fmt(v));before=len(g.trace)
    selected={};decisions=[]
    g.begin('prepare',before+1)
    try:
        for item in v['截至当前的原件']:
            sid=item['id'];raw=item['text']
            assert g.get(('source',sid))==raw
            # Only the material's exact text is supported. This cannot authorize action.
            role='draft only' if '草拟' in raw.splitlines()[0] and '供参考' in raw.splitlines()[0] else 'source text'
            g.put((version,sid),sha(raw),[sid],scope=role)
            g.link(('source',sid),(version,sid),('value','status','scope','sources'))
        for name,node in plan['nodes'].items():
            upstream=(area,'review'+name);r=g.record(upstream)
            assert r['status']=='pending'
            if not r['value']:continue
            i,j=node['span']
            assert v['上一份工作稿'][i:j]==node['text']
            selected[name]=[i,j,node['reads']]
            child=(version,'check/'+name)
            g.put(child,selected[name],['DRAFT','TASK'],status='pending',scope='review current use')
            g.link(upstream,child)
        for a in plan['arcs']:
            if a['state']=='复核':
                assert a['src'] in selected and a['dst'] in selected
                decisions.append([a['src'],a['dst'],a['used']])
        g.commit()
    except Exception:
        if g._open:g.abort()
        raise
    assert sorted(selected)==x['selected']
    packet=pack(dict(截至当期=v,待核范围=selected,复核线索=decisions,
          限制='旧稿与草拟便签只作历史参考。线索不证明事实。以本期授权和适用原件为准，未确认的执行和附件勿记为已完成。'))
    shown=unpack(packet)
    assert shown['截至当期']==v and shown['复核线索']==decisions and packet['tokens']<=16384
    return g,version,packet
def record(g,version,task,work):
    report=inspect_delivery(task,work)
    idx=len(g.trace);old=g.links_at(idx)
    g.begin('work history',idx+1)
    try:
        node=(version,'output/body')
        g.put(node,report['after'],['OUTPUT'],scope='work history only')
        for r in report['cited']:
            if g.record((version,r)):g.link((version,r),node,('value','sources','status','scope'))
        for name,f in report['attachments'].items():
            key=(version,'inline/'+name)
            g.put(key,f['digest'],[name,'OUTPUT'],status='valid' if f['inline'] else 'pending',scope='literal inline only')
            g.link((version,name),key);g.link(node,key)
        g.commit()
    except Exception:
        if g._open:g.abort()
        raise
    assert g.links_at(idx)==old and g.at(node,idx) is None and g.read_for(node,'execute') is None
    return dict(text=report['after'],attachments=report['attachments'],external=report['external_execution'])
def run():
    # Freeze all inputs before opening a single archived output.
    pairs={k:prepare(k) for k in parent.TRIALS}
    rows={}
    for k,(g,v,p) in pairs.items():
        u=unpack(p);task=u['截至当期']
        info=dict(scope=v,old=sha(task['上一份工作稿']),tokens=p['tokens'],sha=p['sha'],
                  selected=len(u['待核范围']),leads=len(u['复核线索']))
        if k in parent.REAL:
            actual=parent.read(parent.H/f'live/{k}/results.json')
            info['old_artifact_only']=record(g,v,task,actual['unique'][actual['arms']['G']]['work'])
        rows[str(k)]=info
    assert rows['wrong2']['scope']!=rows['wrong3']['scope'] and rows['wrong2']['old']==rows['wrong3']['old']
    assert sum(v['leads'] for v in rows.values() if 'old_artifact_only' in v)==53 and sum(v['selected'] for v in rows.values())==99
    return rows
if __name__=='__main__':
    if not __debug__:raise RuntimeError('enable checks')
    rows=run();dest=ROOT/'results/textbridge.json'
    if '--record' in sys.argv:
        with dest.open('x') as f:f.write(fmt(rows)+'\n')
    assert json.loads(dest.read_bytes())==rows
    print('text bridge',len(rows),'4 previously sent tasks',sum(z['leads'] for z in rows.values() if 'old_artifact_only' in z),'largest',max(z['tokens'] for z in rows.values()))
