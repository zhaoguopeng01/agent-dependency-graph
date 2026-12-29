"""Show one shared source once. Key-wise decisions stay separate."""
import json
from copy import copy,deepcopy
from local13 import fmt,fp,require,tokens
from gate12 import assert_actor

class Bundle13Mixin:
    def scope_bundle(self,sid,keys,*,limit=16384):
        require(type(keys) is list and keys and len(set(keys))==len(keys) and
                type(limit) is int and limit>=0,'invalid bundle')
        docs=None;items=[]
        for k in keys:
            q=self.scope_read(k,sid,limit=10**10)
            row,rules,i,title,lines,item=json.loads(q['text'])
            if docs is None:docs=[i,title,lines]
            require(docs==[i,title,lines] and k==row['key'],'different material')
            items.append([row,rules,item])
        body=fmt([docs,items]);n=tokens(body)
        return dict(keys=list(keys),sid=sid,text=body if n<=limit else '',needed=n,over=n>limit,
                    ticket=fp([self._clock(),body]) if n<=limit else None,can_authorize=False)
    def settle_bundle(self,q,decisions,*,reviewer):
        keys=q['keys'];s=q['sid']
        require(not q['over'] and fmt(q)==fmt(self.scope_bundle(s,keys,limit=q['needed'])),'stale bundle')
        require(type(decisions) is dict and set(keys)==decisions.keys(),'missing decision')
        # Only the four mutable maps, holds and append-only events can change.
        # Isolate their touched entries. No graph/archive copies and no partial release.
        stage=copy(self);stage.holds=dict(self.holds)
        stage.book=dict(self.book)
        stage.book['events']=list(self.book['events'])
        for field in ('generation','cert','must'):
            stage.book[field]=dict(self.book[field])
        changes=set()
        for k in keys:
            d=decisions[k]
            require(type(d) is dict and d.keys()=={'reason','lines','verdict'},'decision shape')
            assert_actor(reviewer,d['reason'])
            stage.holds[k]=deepcopy(self.holds[k])
            # settle_scope replaces each map value; no nested certificate writes.
            item=stage.scope_read(k,s,limit=q['needed'])
            changes.update(stage.settle_scope(item,reviewer=reviewer,**d))
        stage._event('shared source read',ticket=q['ticket'],keys=keys,sid=s,actor=reviewer)
        journal=self.book['events']
        journal.extend(stage.book['events'][len(journal):])
        stage.book['events']=journal
        self.book=stage.book;self.holds=stage.holds
        return sorted(changes)
