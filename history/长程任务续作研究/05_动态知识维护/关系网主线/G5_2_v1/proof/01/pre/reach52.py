"""Scoped lexical search plus anchored, byte-addressed on-demand source checks."""
from __future__ import annotations
import json,hashlib,math,re,unicodedata
from collections import Counter,defaultdict
from copy import deepcopy
from g51 import fmt,fp,require,valid
from files14 import RANGE

WORDS=re.compile(r'#?[a-z0-9]+(?:[-_./:][a-z0-9]+)*|[\u3400-\u9fff]+|[^\W\d_]+',re.I)
STOP=set('on to of in do it and or is by an we for from this be with are as what does should is not that the at a here 如何 是否 什么 为何 哪些 为什么 这个 需要 依据 任务 当前 本次 数据 结论 继续 请问 可以 执行 核对 进行 根据 能否 现在 以及 相关 其中 原文 此次'.split())
CORRECT=re.compile(r'更正|修正|勘误|取代|撤回|撤销|不再|修订|作废|废止|终止|无效|取消|否决|废弃|替代|纠正|改为|调整|变化|延期|下线|补充|弃用|变更|反例|失效|修复|推翻|相反|冲突|disput|amend|revis|replac|retract|withdraw|correct|supersed|obsolete|exception|cancel|revok|deprecated|invalid|no longer',re.I)
CONDITION=re.compile(r'(?<!不)仅|除外|例外|必须|适用|限制|如果|除非|无权|未获|不适|尚未|缺失|暂[时停]|不[应能得再允许]|前提|保密|禁止|否认|截至|可见|对外|内部|允许|严禁|资格|需经|改期|最高|最低|限于|条件|但|到期|试用|豁免|only|unless|until|except|denied|must|without|provided that|pending|shall not|cannot',re.I)
DECISION=re.compile(r'\d|研究|检测|检验|实验|结论|确认|故|因此|通过|应|证实|表明|支持|采用|接收|交付|发布|使用|生效|假设|推断|预计|有效|依赖|结果|批准|必须|需要|失败|下降|上升|确定|决定|执行|风险|允许|验证|因而|可用|不可|范围|保留|[a-z]{3}.*\s+[a-z]{3}',re.I)
META=re.compile(r'^\s*(?:#\s+|[=\-]{3,}|[|:\s-]+$|<!--|(?:背景|参考资料|附录|目录|概述|鸣谢|摘要|备注|引言)[。:：]?$)')
HEAD=re.compile(r'^\s*(?:#{1,6}\s|第[一二三四五六七八九十\d]+[章节]|【.{1,38}】|[A-Z ]{4,}\s*$)')
REFERENCE=re.compile(r'(?:第\s*\d+\s*(?:页|节|章)|上文|下文|附件|详见|后文|前述|同上|其余|see also|appendix|footnote|note \d)',re.I)
def features(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    terms=set()
    for w in WORDS.findall(text):
        if not re.match(r'[\u3400-\u9fff]',w):
            if w not in STOP:terms.add(w)
            if w.startswith('#'):terms.add(w[1:])
            if '_' in w or '-' in w:
                terms.update(t for t in re.split('[_-]',w) if len(t)>2 and t not in STOP)
            continue
        if len(w)==1:terms.add(w)
        for n in [2,3]:
            terms.update(w[i:i+n] for i in range(len(w)-n+1) if w[i:i+n] not in STOP)
    return terms
def risk(t):
    flags=[]
    for k,r in [('change',CORRECT),('conditional',CONDITION),('indirect',REFERENCE)]:
        if r.search(t):flags.append(k)
    return flags
def review_gaps(body,items,decoded):
    by=defaultdict(list)
    for i in items:by[i['line']].append(i)
    gaps=[]
    for n,s in enumerate(body.splitlines(),1):
        if not s.strip() or (META.search(s) and not risk(s)):continue
        rows=by[n];rs=risk(s)
        if not rows:
            if decoded or rs or DECISION.search(s) or len(s.strip())>=12:
                gaps.append(dict(line=n,reason='no-objects' if decoded else 'unverified-claim',signals=rs))
        elif rs or any(not i['checks'] or not all(i['checks'].values()) for i in rows):
            gaps.append(dict(line=n,reason='partial-or-qualified',signals=rs))
        elif decoded:
            remainder=s
            for i in rows:
                remainder=remainder.replace('#'+i['object'],'')
                for val in i['observed'].values():
                    if val:remainder=remainder.replace(val,'')
            if re.search(r'[a-zA-Z0-9]|[\u3400-\u9fff]{2,}',re.sub(r'开始时间|开始|时间|场次|会议|地点|线上通知','',remainder)):
                gaps.append(dict(line=n,reason='unchecked-text',signals=rs))
    return gaps

def digest(b):return hashlib.sha256(b).hexdigest()
def index_document(body):
    """Read once at publication. Store terms, digests, offsets, never a second full copy."""
    ptr=1;rows=[];marks=[]
    for i,raw in enumerate(body.splitlines(keepends=True),1):
        b=fmt(raw)[1:-1].encode()
        if HEAD.match(raw):marks.append(i)
        rows.append(dict(start=ptr,length=len(b),chars=len(raw),sha=digest(b),terms=sorted(features(raw)),flags=risk(raw)))
        ptr+=len(b)
    require(ptr+1==len(fmt(body).encode()),'fragment offset mismatch')
    return dict(lines=rows,marks=marks)

class Evidence:
    def _visible(self,path):
        obj=self.x['sources'].get(path)
        require(obj and obj['active'] and obj['readable'] and obj['node'] in self._current14
                and self._heads[obj['node']]['version']==obj['head'] and
                self._heads[obj['node']]['body']==obj['hash'],'unavailable material')
        return obj

    def _slice(self,doc,lo,hi,meter):
        rows=doc['lines'];require(1<=lo<=hi<=len(rows),'bad pointer')
        a=rows[lo-1]['start'];size=rows[hi-1]['start']+rows[hi-1]['length']-a
        h=doc['hash'];storage=self._bytes14
        # A cold disk restore supports SQLite BLOB range reads. In the hot in-memory
        # graph read from the already held version, never reopen the original file.
        if hasattr(storage,'read_fragment') and h in storage.pool:
            piece=storage.read_fragment(h,a,size)
        else:
            text=storage[h]
            require(fp(text)==h,'memory corruption')
            piece=fmt(text).encode()[a:a+size]
            meter['resident_verified']+=len(text.encode())
        for row in rows[lo-1:hi]:
            i=row['start']-a
            require(digest(piece[i:i+row['length']])==row['sha'],'original line changed')
        meter['range_bytes']+=size;meter['reads']+=1
        return json.loads(b'"'+piece+b'"')

    def _posting(self):
        if self._index is None:
            idx=defaultdict(list);names=defaultdict(set);dirs={}
            for path,d in self.x['sources'].items():
                if not d['active']:continue
                for k in features(path):names[k].add(path)
                for i,r in enumerate(d['lines'],1):
                    for k in r['terms']:idx[k].append((path,i))
                    if 'change' in r['flags']:dirs.setdefault(path,[]).append(i)
            self._index=(idx,names,dirs)
        return self._index

    def _changed52(self,path,old,new):
        # Detect unlinked counterevidence independently of existing edges.
        terms=set().union(*(r['terms'] for r in new['lines']))|features(path)
        flag=any(r['flags'] for r in new['lines'])
        for key,review in self.x['reviews'].items():
            if not new['active']:continue   # graph handles loss of a complete branch
            hit=terms.intersection(review['terms'])
            if (hit and (flag or any(s in path for s in review['names']) or
                    any(re.search(r'\d',s) for s in hit) or len(hit)>1)) or (not hit and flag and
                    any('change' in r['flags'] for r in new['lines']) and not terms):
                review['reopen'][path]=new['head']
        # Never let a previously prepared, but unconfirmed, ticket survive a publication.
        self._ephemeral.clear()

    def _rank(self,query,draft,required):
        idx,names,corr=self._posting();docs=self.x['sources']
        count=sum(len(d['lines']) for d in docs.values() if d['active'])
        weights=Counter();hits=defaultdict(Counter);flags=defaultdict(list);missing=[]
        terms=features(query);background=features(draft)
        for t in sorted(terms|background):
            mult=1 if t in terms else .38
            w=mult*(1+math.log1p(count/(1+len(idx.get(t,())))))
            if re.search(r'\d',t):w*=1.6
            for p,i in idx.get(t,()):
                hits[p][i]+=w
            for p in sorted(names.get(t,())):hits[p][1]+=w*.8
        explicit=defaultdict(set)
        for src,start,end in RANGE.findall(query+'\n'+draft):
            if src in docs and docs[src]['active'] and 1<=int(start)<=int(end or start)<=len(docs[src]['lines']):
                explicit[src].update(range(int(start),int(end or start)+1))
            else:missing.append('unresolved-citation')
        for p in dict.fromkeys(required):
            if p not in docs or not docs[p]['active']:
                missing.append('required-material-unavailable')
            else:hits[p][1]+=.1
        for p,ii in explicit.items():
            for i in ii:hits[p][i]+=1e4
        # Inspect revisions even without graph edges or the original filename.
        for p,ii in corr.items():
            if p in hits or not hits or any(s in (query+draft) for s in features(p)):
                for i in ii:hits[p][i]+=.6
        for p,lines in hits.items():
            d=docs[p];weights[p]=max(lines.values())+.08*sum(lines.values())+ (5 if p in required else 0)
            # Distant exceptions must not be hidden by an isolated matching paragraph.
            flags[p]=[i+1 for i,r in enumerate(d['lines']) if r['flags']]
        return weights,hits,flags,missing,explicit

    @staticmethod
    def _ranges(n,points,pad=0):
        out=[]
        for j in sorted(set(points)):
            lo=max(1,j-pad);hi=min(n,j+pad)
            if out and lo<=out[-1][1]+1:out[-1][1]=hi
            else:out.append([lo,hi])
        return out

    def probe(self,*,question,draft='',purpose,limit=4096,required=(),level='auto',refresh=False):
        """A located span is a candidate. Even a reviewed basis never grants execution rights."""
        require(valid(question) and valid(purpose) and type(limit) is int and limit>=0,'query contract')
        require(level in ('auto','line','window','section','full') and isinstance(draft,str),'mode')
        require(isinstance(required,(list,tuple)) and all(valid(p) for p in required),'required locations')
        key=fp([self.scope,purpose,question,draft,list(required)])
        meter=Counter(reads=0,range_bytes=0,resident_verified=0,characters=0)
        prior=self.x['reviews'].get(key)
        if prior and not refresh and level=='auto' and self._usable52(prior):
            # Show only intact alternatives. Never expose inaccessible historical material.
            groups=[branch for branch in prior['groups'] if self._live_group(branch)]
            if len(fmt(groups))+len(prior['claim'])<=limit:
                return dict(scope=self.scope,key=key,state='verified',basis=prior['claim'],sources=groups,
                         ticket=None,steps=['verified-reuse'],evidence=[],meter=dict(meter),issues=[],can_authorize=False)
        ranking,hits,signals,issues,explicit=self._rank(question+' '+purpose,draft,required)
        entries=[];steps=[];remain=limit
        if not ranking:issues.append('no-grounding')
        if prior:issues.append('new-check')
        # Include conflicting documents that do not mention the object directly
        # but cite the primary source. This is retrieval, not an assertion.
        docs=self.x['sources']
        if ranking:
            for name,idxs in self._posting()[2].items():
                if name in ranking:continue
                ties=set().union(*(features(p) for p in ranking))
                if any(ties.intersection(row['terms']) for row in docs[name]['lines']):
                    ranking[name]=.5
                    for i in idxs:hits[name][i]+=1
                    signals[name]=idxs
        # A new source with only a correction tag and no lexical link is
        # a potential exception. Show its locator for independent verification,
        # never treat absence of a keyword as a clearance.
        unseen=[p for p in self._posting()[2] if p not in ranking]
        if unseen and not ranking:
            for p in unseen:
                ranking[p]=.01
                for i in self._posting()[2][p]:hits[p][i]=.01
                signals[p]=self._posting()[2][p]
        for name in sorted(ranking,key=lambda p:(p not in required,p not in explicit,-ranking[p],p)):
            d=self._visible(name);n=len(d['lines'])
            points=sorted(hits[name],key=lambda i:(-hits[name][i],i))
            peaks=[i for i in points if hits[name][i]>=hits[name][points[0]]*.45] or points[:1]
            anchors=set(explicit.get(name,()))|set(peaks)
            qualifiers=set(signals[name])
            chosen=set(anchors)
            if qualifiers:
                for i in qualifiers:issues.extend(d['lines'][i-1]['flags'])
            requested=level
            if level=='auto':
                if explicit.get(name) and not qualifiers:requested='line'
                elif qualifiers or draft or name in required:requested='window'
                else:requested='line'
                if qualifiers and (max(qualifiers|anchors)-min(qualifiers|anchors)>2 or d['marks']):requested='section'
                if any('indirect' in d['lines'][i-1]['flags'] for i in qualifiers) or (
                        qualifiers and (max(qualifiers|anchors)-min(qualifiers|anchors)>6 or
                        len([v for v in d['marks'] if min(qualifiers|anchors)<v<=max(qualifiers|anchors)])>0)):
                    requested='full'
            order=['line','window','section','full']
            # Use positions and the precomputed qualifier index to expand before fetching,
            # then issue only non-overlapping reads for the selected final ranges.
            trace=order[:order.index(requested)+1]
            if requested!='line':chosen|=qualifiers
            if requested=='section':
                for i in sorted(chosen):
                    a=max([1]+[m for m in d['marks'] if m<=i])
                    b=min([n+1]+[m for m in d['marks'] if m>i])
                    chosen.update(range(a,b))
            if requested=='full':chosen=set(range(1,n+1))
            ranges=self._ranges(n,chosen,1 if requested=='window' else 0)
            if qualifiers-set(j for a,b in ranges for j in range(a,b+1)):issues.append('partial-context')
            if requested=='line' and len(points)>len(chosen) and not explicit.get(name):issues.append('partial-context')
            steps.append(dict(path=name,plan=trace,selected=ranges,version=d['version']))
            for a,b in ranges:
                if sum(row['chars'] for row in d['lines'][a-1:b])>remain or remain<=0:
                    issues.append('budget');continue
                text=self._slice(d,a,b,meter)
                if len(text)>remain:
                    # Never shorten a proof to make it fit. A shorter context may be
                    # requested independently, but does not clear this hold.
                    issues.append('budget');continue
                remain-=len(text);meter['characters']+=len(text)
                entries.append(dict(path=name,version=d['version'],head=d['head'],lo=a,hi=b,
                        text=text,mode=requested,hash=fp(text),can_authorize=False))
        if not entries:issues.append('no-grounding')
        if len({x['path'] for x in entries})>1 and 'change' in issues:issues.append('potential-conflict')
        if draft and (risk(draft) or risk(question)):issues.append('verify-conditions')
        if prior and prior['reopen']:issues.append('new-evidence')
        issues=sorted(set(issues))
        forbidden={'no-grounding','required-material-unavailable','budget','partial-context','unresolved-citation'}
        ticket=None
        if entries and not forbidden.intersection(issues):
            ticket=fp([key,self.x['events'],entries,issues])
            self._ephemeral[ticket]=dict(key=key,question=question,purpose=purpose,draft=draft,
                      required=list(required),pointers=[{k:v for k,v in e.items() if k not in ('text','mode','can_authorize')} for e in entries],
                      epoch=self.x['events'],issues=issues)
        state='insufficient' if forbidden.intersection(issues) else (
              'conflict-review' if 'change' in issues or 'potential-conflict' in issues else 'review')
        return dict(scope=self.scope,key=key,state=state,evidence=entries,ticket=ticket,
                    issues=issues,steps=steps,meter=dict(meter),can_authorize=False)


    def _live_group(self,group):
        for ref in group:
            doc=self.x['sources'].get(ref['path'])
            if not doc or not doc['active'] or doc['head']!=ref['head']:return False
            if doc['node'] not in self._current14 or self._heads[doc['node']]['version']!=ref['head']:return False
            if hasattr(self._bytes14,'verify_load'):self._bytes14.verify_load(doc['hash'])
            else:require(fp(self._bytes14[doc['hash']])==doc['hash'],'proof bytes')
        return bool(group)

    def _usable52(self,review,seen=()):
        if review['node'] in seen:return False
        if not all(k in self.x['reviews'] and self._usable52(self.x['reviews'][k],seen+(review['node'],))
                   for k in review.get('parents',[])):return False
        if self._paused or review['reopen'] or review['node'] not in self._current14:return False
        if self._heads[review['node']]['version']!=review['head']:return False
        if any(self._heads.get(name,{}).get('version')!=v or name not in self._current14
               for name,v in review.get('prereq',{}).items()):return False
        return any(self._live_group(group) for group in review['groups'])

    def confirm(self,ticket,*,groups,claim,reviewer,reason,disposition=None,depends=()):
        """Trusted process only. Group members are zero-based indices into exactly
        the rendered evidence, no ad-hoc pointers or unshown substitutions.
        Independent sign-off permits reusing a scoped fact, never executing an action.
        """
        require(valid(reviewer) and valid(reason) and valid(claim) and ticket in self._ephemeral,'unavailable review')
        q=self._ephemeral[ticket];pointers=q['pointers']
        require(self.x['events']==q['epoch'] and self._live_group(pointers),'stale review')
        if set(q['issues']) & {'potential-conflict','change','conditional','new-evidence','verify-conditions'}:
            require(valid(disposition),'address exceptions or disagreement explicitly')
        require(isinstance(groups,list) and groups and all(isinstance(g,list) and g and
              all(type(i) is int and 0<=i<len(pointers) for i in g) and len(set(g))==len(g) for g in groups),'unknown group')
        source_groups=[[pointers[i] for i in branch] for branch in groups]
        require(all(set(q['required'])<=set(t['path'] for t in group) for group in source_groups),'missing required evidence')
        nodes=[];keys={}
        for parent in depends:
            r=self.x['reviews'].get(parent)
            require(r and self._usable52(r) and r['purpose']==q['purpose'] and parent!=q['key'],'invalid parent')
            keys[r['node']]=r['head']
        # Keep the graph in G5's native complete support-group form. Underlying
        # documents, reviewed reusable result and audit are all versioned.
        for branch in source_groups:
            names=sorted({self._visible(p['path'])['node'] for p in branch}|set(keys))
            if names not in nodes:nodes.append(names)
        record=dict(claim=claim,purpose=q['purpose'],reason=reason,reviewer=reviewer,
                    disposition=disposition,groups=source_groups,ticket=ticket,prereq=keys)
        node='approved/'+q['key']
        head=self.file(node,fmt(record),'check',groups=nodes)
        review=dict(record,node=node,head=head,reopen={},parents=list(depends),
                    names=sorted({p['path'] for p in pointers}),
                    terms=sorted(features(q['question']+' '+q['draft']+' '+q['purpose']+' '+claim)))
        self.x['reviews'][q['key']]=review
        del self._ephemeral[ticket]
        return dict(key=q['key'],head=head,can_authorize=False)


    def compare_versions(self,path,*,limit=8192):
        """Audit only. Never merge older evidence into a current answer."""
        d=self._visible(path)
        require(type(limit) is int and limit>=0,'budget')
        prior=next((v for v in reversed(d['past']) if v['active']),None)
        require(prior is not None,'no visible predecessor')
        count=sum(line['chars'] for v in (prior,d) for line in v['lines'])
        m=Counter()
        entries=[] if count>limit else [
            dict(path=path,head=v['head'],version=v['version'],lo=1,hi=len(v['lines']),historical=v is prior,
            text=self._slice(v,1,len(v['lines']),m)) for v in (prior,d)]
        return dict(needed=count,over=count>limit,versions=entries,meter=dict(m),can_authorize=False)

    def locate(self,path,*,lo=1,hi=None,version=None,limit=4096):
        """Only active readable originals. Version is an equality precondition."""
        d=self._visible(path);hi=len(d['lines']) if hi is None else hi
        require(version is None or version==d['version'],'refetch changed original')
        require(type(lo) is int and type(hi) is int and 1<=lo<=hi<=len(d['lines']),'range')
        require(type(limit) is int and limit>=0,'budget')
        n=sum(r['chars'] for r in d['lines'][lo-1:hi]);m=Counter()
        return dict(path=path,version=d['version'],head=d['head'],lo=lo,hi=hi,needed=n,over=n>limit,
            text=None if n>limit else self._slice(d,lo,hi,m),meter=dict(m),can_authorize=False)

    def assess(self,*,purpose,question,draft='',needs=(),limit=4096):
        """Coverage is driven by action prerequisites as well as by successful extraction.
        All outstanding requirements stay explicit, including an entirely absent source.
        This is independent of the table decoder, which can fail or be silent.
        """
        require(type(limit) is int and limit>=0 and not isinstance(needs,str),'requirements')
        want=list(dict.fromkeys([question,*needs]))
        rows=[]
        for i,q in enumerate(want):
            b=limit//(len(want)-i)
            result=self.probe(purpose=purpose,question=q,draft=draft if not i else '',limit=b)
            limit-=result['meter']['characters']+len(result.get('basis',''))
            rows.append(dict(need=q,result=result))
        missing=[x['need'] for x in rows if x['result']['state']!='verified']
        return dict(state='review' if missing else 'verified',unresolved=missing,checks=rows,can_authorize=False)

