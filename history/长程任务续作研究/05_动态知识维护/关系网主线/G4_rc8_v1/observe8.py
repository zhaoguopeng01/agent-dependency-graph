"""Observation replay. Only point-in-time GCN items and the pre-existing public task schema."""
from maintain8 import Archive,UseNet,view,pack,unpack
from adapt_e import Desk,PROJECT,DATES,FIELDS,topics
from collections import defaultdict

NEXT={'DROP':'停止普通跟进，禁用旧分类定位','CHECK':'缺合作组认定，待核',
      'KEEP':'普通候选跟进','LOW':'降低优先级，留作复核，不按撤回处理',
      'TRACK':'按轨迹记录','CASCADE':'按级联记录'}
def policy(key,r):
    f=key[1]
    if f=='action':return NEXT[r['value']],r['status']
    if r['status']!='valid':return '停止沿用',r['status']
    if f=='external':return '仅登记外部报告，不确认对应体','valid'
    if r['scope']=='historical-only':return '只作历史定位，不按普通优先级行动，限原图 90%可信区，平方度','valid'
    return {'area':'90%可信区，平方度，限原图','kind':'分类首位，按该次测算',
            'pos':'J2000 赤经赤纬，度','stream':'轨迹流','p':'两日搜索 p 值'}[f],'valid'

class Observations(Desk):
    def __init__(self):
        super().__init__()
        self.bank=Archive();self.interrupted=False
        self.net={p:UseNet(name,self.bank,policy) for p,name in PROJECT.items()}
    def ingest(self,d):
        if self.interrupted:raise RuntimeError('restore the visible prefix first')
        try:
            if not self.bank.receive(d['id'],d['utc'],d['title'],d['body'],topics(d['title'])):return []
            return self.receive(d)
        except Exception:
            self.interrupted=True
            raise
    @classmethod
    def restore(cls,visible,completed_shifts):
        # Original immutable prefix, never the partially updated staging bank.
        a=cls();boundary=0
        for d in visible:
            while boundary<completed_shifts and d['utc']>=DATES[boundary+1]:
                a.targets.clear();boundary+=1
            a.ingest(d)
        if boundary<completed_shifts:a.targets.clear()
        return a
    def handover(self,p,objs,until):
        if self.interrupted:raise RuntimeError('restore the visible prefix first')
        if self.bank.clock>=until:raise ValueError('use a version frozen before the cutoff')
        n=self.net[p];cards={};pins=defaultdict(set)
        for o in sorted(objs):
            seen=self.bank.find([(p,o)],until)
            if not seen:raise ValueError('no documents')
            data={}
            for field in ('action',*FIELDS[p],'external'):
                row=n.card((o,field))
                if not row:continue
                data[field]=row
                for sid in row[3]:
                    if sid not in seen:raise ValueError('wrong subject')
                    loc=self.anchors[p,o,sid]
                    pin=loc[field] if field in loc else loc['action']
                    pins[sid].update(v for v in (pin if isinstance(pin,list) else [pin]) if v!='title')
            cards[o]=data
        return pack(dict(project=p,before=until,fields=['值','原件状态','范围','依据','用途','执行资格'],
                         missing='截至本期无可用值，勿推定已确认',objects=cards,
                         sources={s:self.bank.clip(s,until,ns) for s,ns in pins.items()}))

def register(packet,period):
    """Materialize only from the exact message. No fallback reads or gold access."""
    data=unpack(packet);p=data['project'];out=[];notes=[]
    for o,rows in data['objects'].items():
        def value(f):
            return rows[f][0] if f in rows and rows[f][-1]=='valid' else '-'
        def src(f):
            if value(f)=='-':return '-'
            refs=set(rows[f][3])
            if f=='area' and len(refs)>1:refs-=set(rows['action'][3])
            sid,=refs
            return sid
        row=dict(project=p,period=str(period),event=o,action=rows['action'][0],
                 authority=src('action'),external=value('external'))
        if p=='gw':
            row.update(map=src('area'),area=value('area'),kind=value('kind'),kindref=src('kind'))
        else:
            ra,dec=value('pos') if value('pos')!='-' else ('-','-')
            row.update(stream=value('stream'),ra=ra,dec=dec,position=src('pos'),p=value('p'),search=src('p'))
        out.append(row)
        notes.append(o+'　'+ '。'.join(r[4]+' '+str(r[0])+' ['+','.join(r[3])+']' for r in rows.values() if r[1]!='revoked'))
    return out,notes
