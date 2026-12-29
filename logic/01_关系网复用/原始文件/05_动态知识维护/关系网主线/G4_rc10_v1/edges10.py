"""Version-bound candidate adjacency for G4. No inference call and no grading data.
Keys are namespaced to a source document, never global authority. The caller
retains original files and supplies a semantic extractor, if available.
"""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent/'G4_rc7_v1'))
import impact7
import relations6
from represent6 import atoms

METHOD='10.1'
LINK=r'(?:根据|依据(?:为)?|依赖(?:于)?|由|基于|以|依照|按照|取自|参见|见|要求|仅当|\b(?:using|given|requires?|based on|from|depends? on)\b)'
INFER=r'(?:推出|才能推出|故可得|导出|得出|共同支持|=>|→|\bimpli(?:es|ed)\b)'
CONDITIONAL=r'(?:若|如果|仅当|除非|才可|方可|可能|尚未|待核|待定|\b(?:if|unless|may|might)\b)'
NEG=r'(?:不依赖|不应依据|不成立|不构成|并非根据|不能由|不能推出|无法推出|不基于|不以|不能根据|无法根据|无关|不支持|不依据|不得依据|不足以支持|并非依据|未采用|unrelated|does not depend|not using|not based on|independent of)'
ATTR=r'(?:上期|上轮|先前|原轮|此前|原定|旧版|前版|上一版|旧轮|历史|previous|former)'
CURRENT=r'(?:本期|本轮|本次|当前|新版|当期|现行|current)'
BRIDGE=r'(?:因此|据此|所以|前述|这些|上述|此项|该项|以上|由此|否则|方可|如通过|才可|该轮|前者|后者|二者|两者|前两项|this requires|therefore)'
NAME=r'(?<![A-Za-z0-9_.-])(?:[A-Za-z][A-Za-z0-9_.-]*|[\u3400-\u9fff]{2,10})(?![A-Za-z0-9_.-])'
def digest(x):
    return sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def _frame(k,text,block,heading,title):
    parts=atoms(text,0)
    return dict(key=k,span=[0,len(text),text],block=block,heading=heading,title=title,
                roles=sorted({key for p in parts for key in p['roles']}),
                qual=sorted({key for p in parts for key in p['qualifiers']}),
                explicit_scope=sorted({loc[2] for p in parts for loc in p['scope']}))

def _tag(text):
    return dict(text=text,stop='',reads=impact7.tags(text,impact7.CHANNELS),
                produces=impact7.tags(text,impact7.CHANNELS))

def _units(parts):
    out=[];block=-1;heading=None;seen=set()
    for item in parts:
        if not isinstance(item,(list,tuple)) or len(item) not in (2,3):
            raise ValueError('expected (key,text[,starts_new_line])')
        k,s=item[:2];newline=item[2] if len(item)==3 else True
        if (not isinstance(k,str) or not k.strip() or k in seen or
            not isinstance(s,str) or not s.strip() or type(newline) is not bool):
            raise ValueError('missing, duplicate or invalid frame')
        seen.add(k)
        is_head=bool(re.match(r'^\s*#{1,6}\s+',s))
        if is_head:heading=k
        if not out or newline or is_head or re.match(r'^\s*[-*+]\s+',s):block+=1
        out.append((k,s,block,is_head,heading))
    return out

def _explicit(frames):
    """Only explicit references in a dependence phrase. Scope disjunction
    and coordinated support remain a group for review, never a proof.
    """
    idx={f['key']:f for f in frames}
    for f in frames:
        dst=f['key'];s=f['span'][2]
        for clause in re.split(r'[。；;！？\n]',s):
            match=re.search(LINK,clause,re.I)
            infer=re.search(INFER,clause,re.I)
            if not match and not infer:continue
            if infer and not match and dst not in clause[infer.end():]:continue
            tail=clause[match.end() if match else 0:].strip()
            tail=re.split(INFER+'|[，,]',tail,maxsplit=1,flags=re.I)[0].strip()
            picks=[]
            for m in re.finditer(r'\[([^\[\]]+)\]|【([^【】]+)】|《([^《》]+)》|'+NAME,tail):
                src=next((x for x in m.groups() if x),m.group())
                if src!=dst and src in idx and src not in picks:
                    picks.append(src)
            if not picks:continue
            neg=bool(re.search(NEG,clause,re.I))
            mode='one'
            if len(picks)>1:
                any_=bool(re.search(r'任选|或者|或|\bor\b',tail,re.I))
                all_=bool(re.search(r'同时|与|并且|和|均|且|\band\b',tail,re.I))
                mode=('any' if any_ else 'all') if any_!=all_ else 'unknown'
            for src in picks:
                yield (src,dst),dict(clause=clause,group=picks,mode=mode,negated=neg)

def bound_receipt(source,edges):
    """Bind a prior extraction to its original [(key,text,block)] input.
    Never attach by filename, by key list alone or by matching quotations.
    """
    expected=digest(source)
    archive=deepcopy(edges)
    def get(rows):
        if digest(rows)!=expected:raise ValueError('semantic source changed')
        return deepcopy(archive)
    get.receipt=digest([expected,archive])
    return get

def _propose(frames,semantic,resolve=_explicit):
    by={f['key']:f for f in frames}
    tags={k:_tag(f['span'][2]) for k,f in by.items()}
    rules={(x['src'],x['dst']):x for x in relations6.links(frames)}
    sem={}
    for e in semantic:
        if not isinstance(e,dict) or any(not isinstance(e.get(x),str) for x in ('src','dst','kind','basis')):
            raise ValueError('incomplete semantic direction')
        edge=e['src'],e['dst']
        if (edge in sem or edge[0]==edge[1] or any(k not in by for k in edge)
            or not e['basis'].strip() or e['kind'] not in ('指代','范围','支撑','操作前提')):
            raise ValueError('invalid semantic direction')
        sem[edge]=deepcopy(e)
    direct=defaultdict(list)
    for pair,why in resolve(frames):direct[pair].append(why)
    pairs=set(rules)|set(sem)|set(direct)
    out=[]
    for pair in sorted(pairs):
        a,b=pair
        l,r=by[a],by[b];s=l['span'][2];t=r['span'][2]
        why={}
        if pair in sem:why['semantic']=[[sem[pair]['kind'],sem[pair]['basis']]]
        if pair in rules:why['rule']=rules[pair]['reason']
        if pair in direct:why['explicit']=[['指名',u['clause']] for u in direct[pair]]
        feature=impact7.use(tags[a],tags[b],why)
        # Contradictory cues, time shifts, or the reverse direction never
        # silently enter the direct-use lane. They remain addressable.
        reasons=[]
        negative={u['negated'] for u in direct.get(pair,())}
        neg=negative=={True} if negative else bool(re.search(NEG,t,re.I))
        if len(negative)>1:reasons.append('conflict')
        if neg:reasons.append('denied')
        if re.search(CONDITIONAL,t,re.I):reasons.append('conditional')
        if (b,a) in pairs:reasons.append('direction')
        if ((re.search(ATTR,s,re.I) and re.search(CURRENT,t,re.I))
             or (re.search(CURRENT,s,re.I) and re.search(ATTR,t,re.I))):reasons.append('scope')
        if any(u['mode']=='unknown' for u in direct.get(pair,())):reasons.append('group')
        if l['title']!=r['title'] and pair not in direct:reasons.append('section')
        same=pair in rules and pair in sem
        cue=bool(re.search(BRIDGE,t,re.I))
        prop=bool(pair in sem and feature['used'] and cue and feature['action'])
        if neg:tier='context'
        elif not reasons and (same or pair in direct or prop):tier='priority'
        elif pair in sem or pair in direct or rules[pair]['propagate']:tier='review'
        else:tier='context'
        out.append(dict(src=a,dst=b,tier=tier,reason=why,barrier=reasons,
                        group=direct.get(pair,[]),channels=feature['used'],
                        anchors=[dict(key=x['key'],text=x['span'][2],qual=x['qual'],scope=x['explicit_scope']) for x in (l,r)],
                        can_authorize=False))
    return out

class EvidenceIndex:
    """Invalidating one document drops all its active edges transactionally.
    Adjacent-text support is non-local. Editing a document invalidates its old
    document-level semantic extraction even if both endpoints survived.
    """
    method=METHOD
    def build(self,frames,semantic,available):
        return _propose(frames,semantic)
    def __init__(self):
        self._source={};self._cache={};self._by_src={};self._frames={}
    def update(self,doc_id,parts,semantic=None,*,extractor='v1'):
        if not isinstance(doc_id,str) or not doc_id.strip():raise ValueError('document id')
        if semantic is not None and (not isinstance(extractor,str) or not extractor):
            raise ValueError('semantic extraction version')
        units=_units(parts)
        version=digest([self.method,doc_id,units,[extractor,getattr(semantic,'receipt',None)] if semantic is not None else None])
        hit=version in self._cache
        current=self._source.get(doc_id)
        if not hit:
            frames=[];delta={}
            for row in units:
                f=self._frames.get(row)
                if f is None:
                    f=_frame(*row);delta[row]=f
                frames.append(f)
            s=semantic([(k,t,b) for k,t,b,_,_ in units]) if semantic is not None else []
            edges=self.build(frames,s,semantic is not None)
            self._cache[version]=dict(edges=edges,frames=frames)
            self._frames.update(delta)
        else:
            delta={}
        old={r['key']:r for r in self._cache[current]['frames']} if current else {}
        frame_map={r['key']:r for r in self._cache[version]['frames']}
        changed=sorted(k for k in set(old)|set(frame_map) if old.get(k)!=frame_map.get(k))
        result=self._cache[version]
        retired=[]
        if current is not None and current!=version:
            stable={(e['src'],e['dst']):e for e in result['edges']}
            retired=[(e['src'],e['dst']) for e in self._cache[current]['edges']
                     if stable.get((e['src'],e['dst']))!=e]
        if current!=version:
            active=defaultdict(list)
            for edge in result['edges']:active[edge['src']].append(edge)
            self._by_src[doc_id]=active
            self._source[doc_id]=version
        return dict(version=version,edges=deepcopy(result['edges']),changed=changed,
                    retired=retired,recomputed_frames=len(delta),cache_hit=hit)
    def affected(self,doc_id,keys,include_review=False):
        d=self._by_src[doc_id]
        tiers={'priority','review'} if include_review else {'priority'}
        return sorted({e['dst'] for k in keys for e in d.get(k,()) if e['tier'] in tiers})
    def review(self,doc_id,changed,*,include_review=True):
        return [deepcopy(e) for k in sorted(set(changed)) for e in self._by_src[doc_id].get(k,())
                if e['tier']=='priority' or (include_review and e['tier']=='review')]

# Extension after counterchecking the initial priority tiers. The initial
# extractor above is still runnable and its output digest is regression-tested.
FULL_NEG=NEG+r'|(?:不再|不应|不得|未|不|并非|无需|无须|不能|无法|并不|从未|没有)(?:以|取决于|需要|来自|依靠|采纳|参考|采用|根据|依赖|基于|使用|由|按|凭)|(?:不能|未能|无法|不足以|不能够)(?:推导出|导出|得出|支持)|\b(?:not|never|without)\b'
FULL_LINK=LINK+r'|仅在|若获|取决于|依靠|来自|采纳|参考|采用|仰赖|沿用|使用|依据是|凭|\b(?:relies on|supported by)\b'
FULL_INFER=INFER+r'|推导出|为(?=.+提供依据)|是(?=.+的(?:依据|前提|基础|条件))|\b(?:supports?|yields?)\b'
MARK=r'\[([^\[\]]+)\]|【([^【】]+)】|《([^《》]+)》|`([^`]+)`|(?<![A-Za-z0-9_.-])[A-Za-z][A-Za-z0-9_@.-]*(?![A-Za-z0-9_.-])'
def _names(s):
    for m in re.finditer(MARK,s):
        yield next((x.strip() for x in m.groups() if x is not None),m.group().rstrip('.'))

def _named(frames):
    """Resolve exact local identifiers. A reference to another conclusion
    must not be attached to the frame that only reports that conclusion."""
    keys={f['key'] for f in frames}
    for f in frames:
        dst=f['key']
        for clause in re.split(r'[。；;！？\n，,]|(?:但|而|且)(?=不|并非|未|依赖|依据|基于)',f['span'][2]):
            link=re.search(FULL_LINK,clause,re.I)
            imply=re.search(FULL_INFER,clause,re.I)
            if not link and not imply:continue
            if imply:
                named=[n for n in _names(clause[imply.end():]) if n in keys]
                if not named or named[0]!=dst:continue
                if link and link.start()>imply.start():link=None
            if link:
                subjects=[n for n in _names(clause[:link.start()]) if n in keys]
                if subjects and subjects[-1]!=dst:continue
            tail=clause[link.end() if link else 0:imply.start() if imply else None]
            names=list(_names(tail))
            ids=list(dict.fromkeys(n for n in names if n in keys and n!=dst))
            if not ids:continue
            mode='one'
            unknown=any(n not in keys and re.fullmatch(r'[A-Z](?:[0-9_.@-]+)?',n) for n in names)
            unknown |= any(n.strip() not in keys for n in re.findall(r'[【《\[]([^】》\]]+)[】》\]]',tail))
            if len(ids)>1:
                optional=bool(re.search(r'任选|或者|或|其一|任一|二选一|\bor\b',tail,re.I))
                joint=bool(re.search(r'同时|与|及|并且|和|均|且|共同|一起|\+|\band\b',tail,re.I))
                mode=('any' if optional else 'all') if optional!=joint else 'unknown'
            if unknown:mode='unknown'
            for src in ids:
                yield (src,dst),dict(clause=clause,group=ids,mode=mode,negated=bool(re.search(FULL_NEG,clause,re.I)))

class AdaptiveEvidenceIndex(EvidenceIndex):
    """Keep weak directions searchable for event-specific review. Without
    semantic coverage, unanswered rule proposals remain open for review."""
    method='10.2'
    def build(self,frames,semantic,available):
        out=_propose(frames,semantic,_named)
        for e in out:
            t=e['anchors'][1]['text']
            if (not available and e['tier']=='context' and 'denied' not in e['barrier']):
                e['tier']='review'
                e['barrier'].append('rule_without_semantics')
            if re.search(r'假设|如果|假如|如需|倘若|仅在|尚待|有待|方能|才会|除非|假定|有可能|暂定|待确认|未确认|待核验|前提是|\b(?:assuming|provided|pending)\b',t,re.I):
                if 'conditional' not in e['barrier']:e['barrier'].append('conditional')
                if e['tier']=='priority':e['tier']='review'
            if 'explicit' not in e['reason'] and re.search(FULL_NEG,t,re.I):
                if 'denied' not in e['barrier']:e['barrier'].append('denied')
                e['tier']='context'
        return out
    def event_review(self,doc_id,version,current):
        """Optional rc6-format adapter. Re-evaluate the full adjacency when
        current evidence changes. No grade, past decision or model required."""
        if self._source.get(doc_id)!=version or not version:raise ValueError('stale graph version')
        import revise7
        item={k:current[k] for k in ('input','refs','conditions')}
        if 't' in current:item['t']=current['t']
        draft=item['input']['上一份工作稿']
        if not all(draft[c['start']:c['end']]==c['fragment'] for c in item['conditions']):
            raise ValueError('unbound text offset')
        stored=self._cache[version]
        old=relations6.infer(item)
        def endpoints(frames):
            return [(r['key'],r['span'][2],r['block']) for r in frames]
        if endpoints(stored['frames'])!=endpoints(old['frames']):raise ValueError('stale graph text')
        # Construct current-use features from the original task and sources.
        # Do not let the static tier filter out a newly relevant use.
        plan=impact7.compile_plan(item,{**old,'edges':[]},[])
        for e in stored['edges']:
            a,b=e['src'],e['dst']
            z=impact7.use(plan['nodes'][a],plan['nodes'][b],e['reason'])
            plan['arcs'].append(dict(src=a,dst=b,why=e['reason'],tier=e['tier'],**z))
        alerts=[]
        for arc in revise7.revise(plan)['arcs']:
            if arc['state']=='复核':
                alerts.append(dict(src=arc['src'],dst=arc['dst'],tier=arc['tier'],
                                   channels=arc['used'],can_authorize=False))
        return dict(version=version,event=digest(item),alerts=alerts)
