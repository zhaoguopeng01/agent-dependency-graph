"""Independent offline inputs and evaluator for G5.4. No graph edges or oracle in jobs."""
from collections import OrderedDict
import csv,io
def read_unit(get,key):
    station=get('inputs/routes.csv',key,'station')
    raw=int(get('inputs/counts.csv',station,'raw'))
    withheld=int(get('inputs/counts.csv',station,'withheld'))
    return 'id,net\nrow,'+str(raw-withheld)+'\n'
def summarize(get,key):
    value=int(get('work/'+key+'.csv','row','net'))
    limit=int(get('inputs/limits.csv',key,'minimum'))
    return 'id,ready\nrow,'+('1' if value>=limit else '0')+'\n'
def instruction(get,key):
    if get('work/'+key+'-flag.csv','row','ready')=='1':
        return '已达到采集量，停止追加。\n'
    return '采集量不足，继续追加。\n'
def dispatch(get,names):
    complete=sum(int(get('work/'+key+'-flag.csv','row','ready')) for key in names)
    return '本期达标 '+str(complete)+' 个分站。\n'

def jobs():
    out={}
    names=['node'+str(i) for i in range(4)]
    for key in names:
        out['work/'+key+'.csv']=(read_unit,key)
        out['work/'+key+'-flag.csv']=(summarize,key)
        out['work/'+key+'.md']=(instruction,key)
    out['work/status.md']=(dispatch,names)
    return out
def series():
    for i in range(1,9):
        route=['n' if i<=2 or i==8 else 's','n','p','q']
        a=[12 if i<4 else 5,12 if i<5 or i==8 else 16,9 if i<7 else 8,21]
        b=[1,1,1,2]
        rows=list(zip(['n','s','p','q'],a,b))
        if i%2==0:rows.reverse()
        docs={'inputs/routes.csv':'id,station\n'+''.join(f'node{j},{x}\n' for j,x in enumerate(route)),
              'inputs/counts.csv':'id,raw,withheld,note\n'+''.join(f'{x},{y},{z},批次{i}\n' for x,y,z in rows),
              'inputs/limits.csv':'id,minimum\n'+''.join(f'node{j},{x}\n' for j,x in enumerate([14,9,8,15 if i<6 else 20]))}
        yield docs
def truth(docs):
    def rows(k):return list(csv.DictReader(io.StringIO(docs['inputs/'+k+'.csv'])))
    data={r['id']:int(r['raw'])-int(r['withheld']) for r in rows('counts')}
    thresholds={r['id']:int(r['minimum']) for r in rows('limits')}
    result={};num=0
    for r in rows('routes'):
        ident=r['id'];value=data[r['station']]
        flag=int(value>=thresholds[ident]);num+=flag
        result['work/'+ident+'.csv']=f'id,net\nrow,{value}\n'
        result['work/'+ident+'-flag.csv']=f'id,ready\nrow,{flag}\n'
        result['work/'+ident+'.md']='已达到采集量，停止追加。\n' if flag else '采集量不足，继续追加。\n'
    result['work/status.md']=f'本期达标 {num} 个分站。\n'
    return result
