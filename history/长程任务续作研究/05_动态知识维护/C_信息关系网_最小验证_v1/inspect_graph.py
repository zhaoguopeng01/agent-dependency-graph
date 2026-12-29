"""Read a sealed point in time and follow any node back to the material or delivery."""
import argparse
import run as original
import run_fixed as fixed
from materials import ROOT, CASES, read, need, fmt, sha

TAGS = original.ORDER

def folder(tag):
    need(tag in TAGS, tag)
    return (fixed.OUT if tag.startswith('R') else original.OUT) / tag

def source(v):
    if v['role'] == '交付件':
        home = folder(v['born'])
        if v['locator'].startswith('review/'):
            home = ROOT/'review'/v['born']
        material = read(home / 'result.json')
        need(v['locator'] == str((home / 'result.json').relative_to(ROOT)), 'artifact path')
        need(v['text'] == material['body'], 'artifact content')
    else:
        path, row = v['locator'].split('#/incoming/')
        expected = CASES / (v['born'] + '.json')
        need(path == str(expected.relative_to(ROOT)) and int(row) >= 0, 'source path')
        material = read(expected)['incoming'][int(row)]
        need(v['id'] == v['born']+'.'+str(int(row)+1), 'source id')
        for k in ('file','role','text','location'):
            need(v[k] == material[k], 'material differs '+v['id'])
    need(v['sha256'] == sha(fmt(material)), 'source checksum '+v['id'])
    return material

def snapshot(tag):
    home = folder(tag)
    engine = fixed if tag.startswith('R') else original
    engine.before_run(False)
    pin = 'protocol_fixed.json' if engine is fixed else 'protocol.json'
    prior = None
    for n in range(1, int(tag[1:])+1):
        step = tag[0]+str(n)
        path = folder(step)
        engine.check(path)
        fp = path/'receipt.json'
        row = read(fp)
        need(row['prior'] == prior and row['tag'] == step, 'history chain')
        need(row['protocol'] == sha((ROOT/pin).read_bytes()), 'protocol')
        prior = sha(fp.read_bytes())
    graph = read(home / 'graph.json')
    need(graph['tag'] == tag, 'as of')
    for v in graph['nodes'].values():
        need(v['born'][0]==tag[0] and int(v['born'][1:])<=int(tag[1:]), 'future material')
        source(v)
    return graph, read(home/'selection.json')

def latest(tag):
    g,s = snapshot(tag)
    path = ROOT/'review'/tag
    if not (path/'receipt.json').exists():
        return g,s
    import resolve
    need(tag in resolve.setup(False), 'review eligibility')
    fixed.check(path)
    receipt = read(path/'receipt.json')
    need(receipt['base'] == sha((folder(tag)/'receipt.json').read_bytes()), 'base')
    need(receipt['protocol'] == sha(resolve.LOCK.read_bytes()), 'review protocol')
    after = read(path/'graph.json')
    for n in after['nodes'].values():source(n)
    return after,read(path/'selection.json')

def main():
    p = argparse.ArgumentParser(description='按当时状态查看实际输入、上下游关系和原始材料')
    p.add_argument('time', choices=TAGS)
    p.add_argument('node', nargs='?')
    p.add_argument('--sources',action='store_true',help='输出底层证据位置和摘要')
    p.add_argument('--before-review',action='store_true',help='查看未决复核之前的状态')
    args = p.parse_args()
    g,s = (snapshot if args.before_review else latest)(args.time)
    print(args.time, '暂停' if s['hold'] else '交付', ' '.join(s['hold'] or s['selected']))
    if not args.node:
        for k,v in g['nodes'].items():
            print(k,g['state'][k],v['file'],v['topic'])
        return
    if args.node not in g['nodes']:
        p.error('本阶段尚无此节点')
    seen=set()
    def visit(k, indent=''):
        v=g['nodes'][k]
        print(indent+k, g['state'][k], v['file'], v['text'])
        print(indent+'  '+v['locator'],v['location'],v['sha256'][:12])
        if k in seen:return
        seen.add(k)
        if args.sources:
            for r in source(v).get('backing', []):print(indent+'  '+fmt(r))
        for e in g['links']:
            if k==e['a'] and e['rel'] in ('采用','依赖','换版','输入'):
                print(indent+'  '+e['rel']+' →',end=' ')
                visit(e['b'],indent+'    ')
    visit(args.node)
    print('该节点的全部直接关系')
    for e in g['links']:
        if args.node in (e['a'],e['b']):print(e['a'],e['rel'],e['b'],e['why'])

if __name__ == '__main__':main()
