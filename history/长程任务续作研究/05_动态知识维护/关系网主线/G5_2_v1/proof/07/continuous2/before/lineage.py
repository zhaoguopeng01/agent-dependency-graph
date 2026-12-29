"""Work-to-work read provenance on the existing G52 graph, stored in its journal.

A returned text is not an approval. A copied passage is an obligation to review
the relation. Only a trusted owner may accept or dismiss that relation.
"""
from copy import deepcopy
from collections import defaultdict
from g52 import fp,require,valid
from reach52 import features,CORRECT
import re

TAG='returned-passage'
def key(path):
    return 'out/'+fp(path)
def visible(row,who):
    return row['type']=='draft' and not row.get('retired') and (row['thread']==who or row['shared'])

class Lineage:
    def __init__(self,g):
        self.g=g
        self.active=defaultdict(dict)
        self.parents=defaultdict(set)
        self.children=defaultdict(set)
        for name,row in self.g.x['actions'].items():
            if row['type']=='draft':self.index(name,row)

    def index(self,k,row):
        for p in self.parents.pop(k,()):self.children[p].discard(k)
        if row.get('retired'):return
        for item in row.get('work',[]):
            if item.get('binding') in ('review','endorsed'):
                p=item['node']
                self.parents[k].add(p);self.children[p].add(k)
    def proposal(self,who,question,item,response,op):
        """Obtain only what was actually returned by the existing permitted read.
        Keep the bytes in memory until the end of this turn. Only fingerprints,
        locations and lineage go to the durable store.
        """
        g=self.g;g.available52()
        require(op in ('check','open') and item['kind']=='draft','not work')
        k=item['node'];p=g.x['actions'][k]
        require(visible(p,who) and item['rev']==p['head'][:24] and
            p['head']==g._heads[k]['version'] and item['id']==g._head52('draft',k),'unknown or changed work')
        mode='raw';review=None;seal=None
        if op=='check':
            if response.get('state')!='verified':return None
            require(g.draft_state(p,question=question)=='verified','unverified claim')
            review=p['review'];a=g.x['reviews'][review]
            body=response['basis']
            require(a['claim']==body and a['task']==fp(question) and
               response['sources']==[x for x in a['groups'] if g._live_group(x)],'different returned claim')
            seal=a['head'];mode='checked'
        else:
            body=response['text']
            require(response['kind_of_record']=='previous work' and response['rev']==item['rev'] and
                  response['id']==item['id'] and body in g._body14(k),'not the opened passage')
        if not body.strip():return None
        return (dict(scope=g.scope,reader=who,question=fp(question),node=k,head=p['head'],mode=mode,
                     review=review,seal=seal,returned=fp(body),length=len(body),response=fp(response)),body)

    def deliver(self,token,*,who,question,call,turn,request):
        rec,body=token;g=self.g
        require(valid(call) and valid(turn) and valid(request) and who==rec['reader'] and rec['scope']==g.scope
                and rec['question']==fp(question) and rec['returned']==fp(body),'misrouted response')
        p=g.x['actions'].get(rec['node'])
        require(p is not None and visible(p,who),'private or retired work')
        seq=(rec['node'],rec['head'],rec['returned'],rec['seal'])
        event={**rec,'call':call,'turn':turn,'request':request}
        event['read_id']=fp(event)
        self.active[(who,fp(question),turn)][seq]=(event,body)
        g.x['trail'].append(dict(kind='returned-work',**event))
        return deepcopy(event)

    def forget(self,who):
        for k in list(self.active):
            if k[0]==who:del self.active[k]

    def valid_parent(self,edge,row):
        p=self.g.x['actions'].get(edge['node'])
        if not p or not visible(p,row['thread']) or p['head']!=edge['head'] or p['node'] not in self.g._current14:return False
        if self.g._heads[p['node']]['version']!=p['head']:return False
        if edge['mode']=='checked':
            r=self.g.x['reviews'].get(edge['review'])
            return bool(p.get('review')==edge['review'] and r and r['head']==edge['seal']
                      and fp(r['claim'])==edge['returned'] and self.g.draft_state(p,question=row['question'],
                            purpose=row['purpose'])=='verified')
        return self.g.draft_state(p)!='changed'

    @staticmethod
    def _place(v,raw,body):
        """Recalculate even when the first offset coincides. Exact counts and
        a bounded location sample keep a repeated boilerplate sentence finite.
        """
        v.pop('disposition',None)
        v.pop('line',None)
        v.update(location=None,binding='observed',occurrences=0,locations=[],truncated=False)
        if sum(c.isalnum() for c in body)<6:return
        offset=0;line=1
        while True:
            i=raw.find(body,offset)
            if i<0:break
            line+=raw.count('\n',offset,i)
            if not v['occurrences']:
                v.update(binding='review',location=[i,i+len(body)],line=line)
            v['occurrences']+=1
            if len(v['locations'])<32:v['locations'].append([i,i+len(body),line])
            else:v['truncated']=True
            line+=int(raw[i]=='\n');offset=i+1

    def link(self,name,turn,previous=None):
        """Bind witnessed reads to the actual version of a newly observed file.
        Identical quotations cannot receive an automatic certificate.
        """
        g=self.g;k=key(name);row=g.x['actions'][k];g.available52()
        require(row['name']==name and g._heads[k]['version']==row['head'] and not row['review'],'target is not a new draft')
        reads=self.active.get((row['thread'],fp(row['question']),turn),{})
        old=previous.get('work',[]) if previous else []
        if not reads and not old:
            self.index(k,row);return []
        raw=g._body14(k)
        keep={};earlier=''
        if previous:
            require(previous['node']==k and previous['scope']==row['scope'] and
                    previous['question']==row['question'] and previous['purpose']==row['purpose'] and
                    visible(previous,row['thread']),'inaccessible previous version')
            seq=previous['seq']
            require(type(seq)==int and 0<seq<=len(g._log14),'no previous historical version')
            saved=g._log14[seq-1]
            require(saved['path']==k and saved['version']==previous['head'] and
                    previous['head']==g._heads[k]['previous'],'previous version mismatch')
            digest=previous.get('work_text_hash',saved['body'])
            require(saved['body']==digest,'historical content drift')
            earlier=g._bytes14[digest]
            require(fp(earlier)==digest,'wrong historical body')
            for e in old:
                if not e.get('location'):continue
                i,j=e['location'];body=earlier[i:j]
                require(body and fp(body)==e['returned'],'wrong historical quotation')
                v=deepcopy(e)
                self._place(v,raw,body)
                if v['location']:keep[v['node'],v['returned']]=v
        for event,body in reads.values():
            if k==event['node']:continue
            v=deepcopy(event)
            self._place(v,raw,body)
            pair=(v['node'],v['returned'])
            prior=keep.get(pair)
            if v['location'] and (not prior or prior['binding']=='observed') and earlier:
                # A sentence that already existed was not introduced by this
                # read. Count overlapping matches just like _place, to distinguish
                # relocation from an additional occurrence.
                old_positions={}
                self._place(old_positions,earlier,body)
                if old_positions['occurrences']>=v['occurrences']:
                    v.update(binding='observed',pre_existing=True,location=None)
            if prior and prior['mode']=='checked' and v['mode']=='raw' and prior['head']==v['head']:continue
            keep[pair]=v
        items=list(keep.values())
        if items:
            row['work_text_hash']=g._heads[k]['body']
            row['work']=items
            for v in items:
                if v['binding']!='review':continue
                # Reuse the existing G52 guard for draft references. This adds a
                # review obligation, not a factual or automatically trusted edge.
                row['anchors'].append(dict(kind='draft',node=v['node'],source=v['head'],
                        via=TAG,read_id=v['read_id'],line=v['line']))
            g.x['trail'].append(dict(kind='work-candidates',target=k,head=row['head'],
                    edges=[dict(read_id=v['read_id'],binding=v['binding'],location=v['location']) for v in items]))
        self.index(k,row)
        return deepcopy(items)

    def impact(self,changed):
        """Traverse only monitored reverse edges. A read-only trace does not
        cause invalidation. G52 owns all checked support groups and cascading.
        """
        # A node visited as an input can become dirty later in this same
        # propagation. Requeue on a new marker only. The finite set of read IDs
        # bounds the work even with circular, unconfirmed references.
        todo=sorted(set(changed));found=[]
        while todo:
            p=todo.pop()
            for k in sorted(self.children.get(p,())):
                row=self.g.x['actions'][k]
                if row.get('retired'):continue
                stale=[e for e in row.get('work',[]) if e['node']==p and e['binding'] in ('review','endorsed')
                       and not self.valid_parent(e,row)]
                if not stale:continue
                marks={'@prior/'+x['read_id'] for x in stale}
                if marks.issubset(row['dirty']):continue
                row['dirty']=sorted(set(row['dirty'])|marks)
                todo.append(k)
                found.append(dict(target=k,head=row['head'],prior=p,reads=[x['read_id'] for x in stale]))
        if found:self.g.x['trail'].append(dict(kind='work-invalidated',edges=deepcopy(found)))
        return found

    def approve(self,name,*,reject=None,**kw):
        """Owner only. Dismissals are specific to one retrieved passage, its
        reviewed draft and exact decision. A prior accepted dependency cannot
        be removed by silently omitting it on subsequent reviews.
        """
        g=self.g;k=key(name);row=g.x['actions'][k];reject={} if reject is None else reject
        pending={x['read_id']:x for x in row.get('work',[]) if x['binding'] in ('review','endorsed')}
        require(type(reject)==dict and set(reject)<=pending.keys() and all(valid(v) for v in reject.values()),
                'undocumented dismissal')
        deps=set(kw.get('depends',()))
        for rid,x in pending.items():
            p=g.x['actions'][x['node']]
            if rid in reject:
                require(x['binding']=='review' and p.get('review') not in deps,'cannot drop or also rely on this premise')
            else:
                require(self.valid_parent(x,row) and p.get('review') and p['review'] in deps,
                        'missing explicit dependency or obsolete passage')
        prior=row['anchors'];remain=[a for a in prior if not (a.get('via')==TAG and a['read_id'] in reject)]
        row['anchors']=remain
        try:
            ret=g.owner_check(name,**kw)
        except Exception:
            row['anchors']=prior
            raise
        row['approval_epoch']=g.x['events']
        for rid,x in pending.items():
            if rid in reject:
                x.update(binding='dismissed',disposition=reject[rid])
            else:x['binding']='endorsed'
        if pending:
            g.x['trail'].append(dict(kind='resolved-work-candidates',review=ret['key'],head=row['head'],target=k,
                     accepted=sorted(set(pending)-set(reject)),dismissed=deepcopy(reject)))
        self.index(k,row)
        return ret

    def limit_context(self,before,paths):
        """Do not revoke an independent, verbatim fact when the only weak
        overlap is a relative time label in the assignment and an already
        known unrelated document has only a non-zero measurement change.
        Never discard the new input or the question when checking the action.
        """
        g=self.g
        if len(paths)!=1:return []
        path=paths[0]
        d=g.x['sources'].get(path)
        if not d or not d['active'] or not d['past']:return []
        old=d['past'][-1]
        if not old['active'] or not old['readable'] or old['hash']==d['hash']:return []
        results=[];delta=None
        for k,state in before.items():
            if state!='verified':continue
            row=g.x['actions'][k]
            rev=g.x['reviews'].get(row.get('review'))
            if (not rev or rev['reopen']!={path:d['head']} or k not in g._current14 or
                    set(row['dirty'])-{path} or path in row['uses'] or path in row['links'] or
                    path in rev['names'] or row.get('upstream') or row.get('anchors') or
                    rev.get('parents') or old['rev']>row.get('approval_epoch',-1) or
                    len(rev['groups'])!=1 or len(rev['groups'][0])!=1):continue
            if delta is None:
                prev=g._bytes14[old['hash']];now=g._body14(d['node'])
                require(fp(prev)==old['hash'] and fp(now)==d['hash'],'publication mismatch')
                if not only_measurement(prev,now):return []
                delta=features(now)|features(path)|features(prev)
            hit=delta&(set(row['terms'])|set(rev['terms']))
            # All intersecting features must occur ONLY in the task scope.
            if (not hit or not hit<=TIME or not hit<=features(row['question']) or
                    delta&features(rev['claim']) or delta&features(row['name'].rsplit('.',1)[0])):continue
            a=rev['groups'][0][0]
            if not g._live_group([a]):continue
            witness=g._visible(a['path'])
            if a['lo']!=1 or a['hi']!=len(witness['lines']):continue
            body=g._body14(witness['node']).strip()
            if (len(body)<8 or body!=rev['claim'].strip() or body!=g._body14(k).strip()
                or any(s in now or s in prev for s in [a['path'],row['name']])
                or delta&features(a['path'].rsplit('.',1)[0])
                or features(body)&TIME):continue
            # Every prior support must still be live. Do not revive an earlier
            # pending review, a failed check, or a changed support version.
            if not g._usable52({**rev,'reopen':{}}):continue
            rev['reopen'].pop(path)
            row['dirty']=[p for p in row['dirty'] if p!=path]
            event=dict(kind='assignment-overlap-only',node=k,revision=row['head'],review=row['review'],
                       source=path,old=old['head'],new=d['head'],hit=sorted(hit),basis=a['head'])
            g.x['trail'].append(event);results.append(deepcopy(event))
        return results

TIME=set('本周 本月 本期 当日 下周 下月 昨天 今天 明天 今年 明年 当周 下期 today tomorrow yesterday week month'.split())
MEASURE=re.compile(r'(?:[1-9][0-9]*(?:\.[0-9]+)?|[一二三四五六七八九十百千万两]+)(?=分钟|小时|天|毫秒|秒|米|千米|公里|吨|千克|公斤|升|台|件|\s+(?:hours?|minutes?|days?|kg|km)\b)',re.I)
EXCLUDE=re.compile(r'不得|无效|严禁|取消|撤|暂停|必须|禁止|暂缓|不能|缺少|统一|全体|所有|普遍|例外|否决|拒绝|作废|强制|must|ban|forbid|denied|cannot|without|no longer|\ball\b',re.I)
def only_measurement(prev,now):
    if prev==now or not prev.strip() or len(prev)>4096 or len(now)>4096:return False
    if any(CORRECT.search(t) or EXCLUDE.search(t) for t in (prev,now)):return False
    a=list(MEASURE.finditer(prev));b=list(MEASURE.finditer(now))
    return len(a)==len(b)==1 and prev[:a[0].start()]==now[:b[0].start()] and prev[a[0].end():]==now[b[0].end():]
