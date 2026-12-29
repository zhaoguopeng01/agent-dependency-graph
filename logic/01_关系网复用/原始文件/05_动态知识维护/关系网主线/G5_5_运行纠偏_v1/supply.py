"""Purpose-filtered transport. A Desk lives for exactly one reader context."""
from collections import defaultdict
from copy import deepcopy
from admission import need, pin

def ranges(numbers):
    out=[]
    for n in sorted(set(numbers)):
        if out and n==out[-1][1]+1: out[-1][1]=n
        else: out.append([n,n])
    return out

def group(refs):
    spans=defaultdict(set)
    for key,a,b in refs: spans[key].update(range(a,b+1))
    return [[key,lo,hi] for key,nums in spans.items() for lo,hi in ranges(nums)]

def prepare(pool):
    bodies={}; ids={}; index={}
    for k,v in pool.items():
        identity=(v['path'],v['text'])
        b=None
        if v['text'] is not None:
            b=ids.setdefault(identity,'p'+str(len(ids)+1))
            bodies[b]=v['text']
        index[k]=[v['path'],v['stage'],v['kind'],b]
    return index,bodies

def suggests(advice,route,paths):
    # Only deliver opinions pertinent to this work. Keep an on-demand ledger.
    focus=route['focus']; selected=[]; extra=[]; rest=[]
    for k,r in advice['items'].items():
        if r['path'] not in paths or k not in focus: continue
        if k in advice['queues']['review']: selected.append(k)
        elif k in advice['queues']['refresh_only']: extra.append(k)
        else: rest.append(k)
    return dict(priority=selected, factual=extra, other=rest)

class Desk:
    """Trusted dispatcher. Expose only request() replies, never this Python object."""
    def __init__(self,role,packet,items,instruction,*,advice=None,route=None,paths=(),history=None):
        self.role=role
        self.packet=packet
        self.items=items
        self.instruction=instruction
        self.advice=advice
        self.route=route
        self.paths=set(paths)
        self.history=history
        self.index,self.body=prepare(packet['evidence'])
        self.rows={b:x.splitlines(True) for b,x in self.body.items()}
        self.held=defaultdict(set)
        self.sent=defaultdict(set)
        self.log=[]
        self.closed=False
        self.kbyfile={r[0]:k for k,r in self.index.items() if r[2]=='current'}
        self.alias_saved=0

    def _fetch(self,k,a=1,b=None,*,again=False):
        path,stage,kind,body=self.index[k]
        need(body is not None,'withdrawn evidence has no text')
        lines=self.rows[body]
        if b is None:b=len(lines)
        if not lines and a==1 and b==0: return [k,body,0,0,[]]
        need(type(a) is int and type(b) is int and 1<=a<=b<=len(lines),'bad source range')
        ask=set(range(a,b+1)); supplied=self.held[body]
        novel=ask if again else ask-supplied
        self.alias_saved+=len(ask)-len(novel)
        parts=[[lo,hi,''.join(lines[lo-1:hi])] for lo,hi in ranges(novel)]
        supplied.update(ask); self.sent[k].update(ask)
        return [k,body,a,b,parts]

    def _start(self):
        p=self.packet
        r=dict(role=self.role,task=p['task'],stage=p['stage'],purpose=p['purpose'],
               instruction=self.instruction,policy=p.get('rules',[]),
               locator='e=[path,stage,kind,body]. Read returns [e,body,start,end,[[first,last,text]]]. '
                       'Other lines already sent in this context. Use full to resend. A shared body does not renew authority.',
               changes=p.get('changes',[]),sources=self.index)
        if self.role!='author':
            r['items']=self.items
            if p.get('coverage'): r['coverage']=p['coverage']
            return r
        menu=suggests(self.advice,self.route,self.paths)
        r['drafts']={k:self.history(k,None) for k in sorted(self.paths)}
        r['review']=[self._note(i) for i in menu['priority']]
        r['factual']=[self._note(i) for i in menu['factual']]
        r['unreviewed']=[k for k in self.route['deferred'] if self.advice['items'][k]['path'] in self.paths]
        # Keep disagreement visible even when the model calls the claim stable.
        # These are pointers to possible changes, not determinations of impact.
        linked={}
        for i in menu['other']:
            for key in self.advice['items'][i]['cite']:
                if key in self.route['incoming'] and i not in linked.setdefault(key,[]):
                    linked[key].append(i)
        r['possible_updates']={k:v for k,v in linked.items() if v}
        r['other']=menu['other']
        r['field_results']=[[i['path'],i['id']] for i in self.items
            if i['id'] in self.route['derived'] and i['path'] in self.paths]
        r['unlinked_changes']=self.route['orphans']
        r['notice']='possible_updates 是未定线索，含原判断维持但有相关新增材料的项，可用 related 查希望核对的旧行及可能相关的新件。未复核项不表示有效。交付前检查新来件与旧稿的联系。可调取任一稿件、建议、声明区间、原文全文。建议没有授权效力。'
        return r

    def _note(self,i):
        a=self.advice['items'][i]
        return [i,a['path'],a['first'],a['last'],a['status'],a['basis']['mode'],
                a['reason'],a['basis'].get('reason',''),a['cite']]

    def request(self,op,*args):
        need(not self.closed,'expired review context')
        need(self.log or op=='start','start with a new reader context')
        if op=='start':
            need(not self.log and not args,'only start once')
            result=self._start()
        elif op in ('range','full'):
            result=self._fetch(*args,again=op=='full')
        elif op=='segments':
            result=[self._fetch(*ref) for ref in group(args[0])]
        elif op=='changes':
            ids=dict.fromkeys(ev[z] for ev in self.packet['changes'] for z in ('old','new') if z in ev)
            result=[self._fetch(k) for k in ids if self.index[k][3] is not None]
        elif op=='origins':
            # Provisions the named text once, preserves each original edition in the index.
            keys=set(args[0])
            need(keys<={d['id'] for d in self.items},'unknown draft scope')
            refs=[]
            for d in self.items:
                if d['id'] in keys:
                    refs.extend((o['evidence'],o['first'],o['last']) for o in d.get('declared',[]))
            result=[self._fetch(*ref) for ref in group(refs)]
        elif op=='find':
            q=args[0].casefold()
            need(q,'empty query')
            result=[]
            for body,lines in self.rows.items():
                ids=[k for k,v in self.index.items() if v[3]==body]
                for n,line in enumerate(lines,1):
                    if q in line.casefold(): result.append([ids,self._fetch(ids[0],n,n)])
        elif op=='related' and self.role=='author':
            key=args[0]
            need(key in self.advice['items'],'unknown item')
            ids=[k for k,idx in self.route['hits'].items() if key in idx]
            result=dict(matched=ids,unlinked=self.route['orphans'],exhaustive=False)
        elif op=='checked' and self.role=='author':
            key=args[0]
            need(key in self.route['derived'],'not a currently checked operation')
            row=next(d for d in self.items if d['id']==key)
            result=dict(path=row['path'],value=self.history(row['path'],None),
                        inputs=row['checked_inputs'],scope='computed output only')
        elif op=='note' and self.role=='author':
            key=args[0]
            need(key in self.route['focus'],'unassessed, inspect the draft and the sources')
            result=self._note(key)
        elif op=='history' and self.role=='author':
            result=self.history(*args)
        elif op=='item' and self.role=='author':
            result=next(d for d in self.items if d['id']==args[0])
        else: raise ValueError('unknown operation')
        self.log.append([[op,*deepcopy(args)],deepcopy(result)])
        return deepcopy(result)

    def finish(self,reply):
        need(self.log and self.log[0][0]==['start'] and not self.closed,'uninitialized reader')
        self.closed=True
        return dict(role=self.role,exchanges=len(self.log),trace=pin(self.log),reply=pin(reply),
                    repeated_lines=self.alias_saved,versions=len(self.index),bodies=len(self.body),
                    supplied=sum(len(x) for x in self.held.values()))
