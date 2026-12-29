"""Pre-reported counts from earned receipts, without substituting repaired runs."""
from blind import *
from current import sample
def metrics():
    ends=[k for k in range(1,16) if gate(k).with_name('stop.json').is_file()]
    done=[k for k in range(1,16) if k not in ends]
    doneg=[sample(k) for k in done]
    r=read(ROOT/'current.json')
    impact=[]
    for k in done+ends:
        a=sample(k)
        if a['t']==1:continue
        h=sample(stepnum(a['id'],a['t']-1))
        ids={v['事项'] for v in h['packet']['本期候选']}
        proposed=set(a['packet']['上稿共用来源且本次应复查的事项'])
        assert proposed<=ids
        unchanged=[p['key'][1] for p in a['trace'][-2]['patch'] if p['key'][0]=='condition' and p['before'] and
            p['after']['scope']!='历史未复核' and all(p['before']['value'][s]==p['after']['value'][s] for s in ['仅指此条件','状态'])]
        impact.append(dict(k=k,diagnostic=k in ends,prior=len(ids),review=len(proposed),same_text_state=unchanged))
    org=[v for s,v in r.items() if s.isdigit()]
    def tokens(p):
        msg=read(p/'maintain/try1/answer.json')['raw']['choices'][0]['message']['content']
        return [count(msg),len(json.loads(msg)['items'])]
    repair=[]
    for k in ends:
        loc=(ROOT/'bounded' if k==9 else gate(k).with_name('bounded'))
        s=sample(k)
        assert s['prev']==read(gate(k).with_name('stop.json'))['G']['prev']
        assert count(s['visible'])<=16384 and s['packet_tokens']<=16384
        repair.append(dict(k=k,primary=tokens(spot(k,'G')),bounded=tokens(loc),reject=s['meta']['reject'],
            prior_unchecked=s['meta']['unreviewed'],packet_tokens=s['packet_tokens'],unbound=s['unbound']))
    callrows=[read(f) for f in ROOT.rglob('usage.json')]
    return dict(fails=ends,finished=done,proposal=sum(len(x['answer']['items']) for x in doneg),
       located=sum(len(x['packet']['本期候选']) for x in doneg),trace_bytes=sum(len(fmt(x['trace']).encode()) for x in doneg),
       review=impact,bounded=repair,
       current=dict(archive=sum(x['archive'] for x in org),reviewed=sum(x['reviewed'] for x in org),
         positive=sum(x['positive'] for x in org),old_source=sum(len(x['replaced']) for x in org),
         unchecked=sum(len(x['unchecked']) for x in org),disagree=sum(x['direct_diff'] for x in org)),
       same_windows={a:sum(read(spot(k,a)/'receipt.json')['total'] for k in done) for a in ARMS},
       package_peak={a:max(read(spot(k,a)/'receipt.json')['packet_tokens'] for k in done) for a in ARMS},
       total_wall_seconds=sum(v['wall'] for v in callrows),retries=sum(v['retries'] for v in callrows),
       all_input=sum(v['input'] for v in callrows),all_cached=sum(v['cached'] for v in callrows),all_output=sum(v['output'] for v in callrows))
if __name__=='__main__':
    x=metrics();print(x)
    if '--save' in sys.argv:put(ROOT/'metrics.json',x)
