"""Source and delivery checks for the report. Outputs do not enter the experiment."""
from measures import *
def check(save):
    source=[]
    for i in [1,2]:
        raw=P/f'sources/T{i}/docs/ref/contrib/staticfiles.txt'
        value=raw.read_text().splitlines()[301]
        assert 'CSS and JavaScript files' in value
        source.append(value)
    assert len(set(source))==1
    r=g.read(RUN/'T2/G2/result.json')
    d={v['id']:v for v in r['state']['packet']['docs']}
    for key in ['1D05d','2D12d']:assert source[0]in d[key]['text']
    item,=[v for v in r['state']['state'] if v['key']=='manifest-50-reference-scope']
    note=r['state']['packet']['note']
    assert '这是两版文档所列范围的差别' in item['why'] and item['why']in note
    assert set(['1D05d','2D12d'])<=set(sum(item['groups'],[]))
    u=g.read(S/'T2/G2/result.json')['answer']
    match,=re.findall(r'两版参考都列出 CSS 和 JavaScript 的 source-map 注释处理[^。]*。',u['body'])
    h=g.read(P/'residual_B4.json')
    assert '2D12e'not in h['read'] and '2D12e'not in h['selected']
    assert '2D12c–f'in h['packet']['note']
    logs={}
    for p in (RUN/'T2/B4').glob('*/request.json'):
        t=g.read(p)['messages'][0]['content']
        if '2D12e'in t:logs[p.parent.name]='L435-445'in t
    assert logs['encode01'] and not logs['reread']
    full=g.read(P/'inputs/T1.json')['docs']+g.read(P/'inputs/T2.json')['docs']
    t=g.read(P/'trace_2.json')['arms']
    assert not t['G3']['additional_by_backtracking'] and not t['G3']['replaced']
    assert set(t['G3']['old_read'])==set(t['G3']['prefetch'])
    witness=g.read(P/'trace_2.json')['common']['witness']
    assert all(k.startswith('2')for k in witness)
    history={}
    for a in ['B3','G2','G3']:
        x=g.read(S/'T2'/a/'result.json')['answer']
        history[a]=[v for v in x['sources']if any(k.startswith('1')for k in v['refs'])]
        assert any('1D06a'in v['refs']and '2D13a'in v['refs']for v in history[a])
    out=dict(source_line_302=source,claim=item,writer_body_match=match,
             b4_2D12e_content_in_request=logs,
             all_D_size=count(dict(note='',docs=full)),citing_T1=history)
    stable(P/'evidence_checks.json',out,save)
    print(out['all_D_size'],{a:len(v)for a,v in history.items()})
if __name__=='__main__':check('--build'in sys.argv)
