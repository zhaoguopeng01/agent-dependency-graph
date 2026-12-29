"""Content-exact, source-bound aliases. Pure local code. No network, model or history mutation."""
from dataclasses import dataclass
from types import MappingProxyType
from hashlib import sha256
from copy import deepcopy
import json

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def digest(data):
    return sha256(data).hexdigest()

def stamp(d):
    return digest(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())

@dataclass(frozen=True)
class Index:
    seals:object
    aliases:object
    proof:object

    @classmethod
    def from_verified(cls,snapshots):
        """snapshots contain only hash-checked input objects, signed manifest and original root."""
        seals={};aliases={};proof={}
        for number,b,manifest,root in snapshots:
            tag=manifest['tag']
            require(manifest['stage']==f'T{number}' and manifest['commit'],'stage')
            files={x['path']:x for x in manifest['files']}
            require(len(files)==len(manifest['files']),'duplicate file')
            originals={};paths=set()
            for record in b['raw']:
                uid=record['id'];meta=b['meta'][uid];loc=meta['loc']
                require(uid not in seals and loc not in paths and uid.startswith(f'{number}F'),'duplicate or invalid source id')
                require(uid==meta['src'] and meta['tag']==tag and record['file']==tag+'/'+loc,'origin')
                content=record['text'].encode()
                entry=files[loc]
                require(digest(content)==entry['sha256'] and len(content)==entry['bytes'] and
                        (root/loc).read_bytes()==content and entry['lines']==len(content.splitlines()),'original changed')
                originals[uid]=record;seals[uid]=stamp(record);paths.add(loc)
            for view in b['docs']:
                uid=view['id'];meta=b['meta'][uid];fid=meta['src']
                require(uid not in seals and uid.startswith(f'{number}D') and fid in originals,'bad view')
                raw=originals[fid]
                require(meta['loc']==b['meta'][fid]['loc'] and meta['tag']==tag and
                    view['file'].partition('#')[0]==raw['file'] and view['role']==raw['role'],'origin mismatch')
                seals[uid]=stamp(view)
                entry=files[meta['loc']]
                marker='L1-'+str(entry['lines'])+'\n'
                if view['text']!=marker+raw['text']:
                    continue
                require(fid not in aliases,'ambiguous full view')
                aliases[fid]=uid;aliases[uid]=fid
                proof[fid]=dict(view=uid,stage=number,tag=tag,commit=manifest['commit'],
                    loc=meta['loc'],lines=entry['lines'],sha256=entry['sha256'])
        return cls(MappingProxyType(seals),MappingProxyType(aliases),MappingProxyType(proof))

    def visible(self,records):
        seen=set()
        for d in records:
            uid=d['id']
            require(uid not in seen and self.seals.get(uid)==stamp(d),'unverified or duplicate visible document')
            seen.add(uid)
        return frozenset(seen)

    def lookup(self,uid,seen):
        if uid not in self.seals:return None
        if uid in seen:return uid
        candidate=self.aliases.get(uid)
        return candidate if candidate is not None and candidate in seen else None

    def resolve(self,choice,records):
        """Only map reference slots. Do not edit requests, item keys or the original response."""
        seen=self.visible(records)
        out=deepcopy(choice)
        edits=[];stops=[];pending=set()
        require(isinstance(out,dict) and isinstance(out.get('read'),list) and 
                all(isinstance(u,str) and u.strip() for u in out['read']) and
                isinstance(out.get('items'),list),'invalid selection shape')
        for x in out['items']:
            require(isinstance(x,dict) and isinstance(x.get('key'),str) and x['key'].strip() and
                    all(isinstance(x.get(q),list) for q in ('policy','context','evidence')) and
                    all(isinstance(group,list) for group in x['evidence']),'invalid item shape')
            require(all(isinstance(uid,str) and uid.strip() for slot in [x['policy'],x['context'],*x['evidence']]
                        for uid in slot),'invalid id type')
        keys=[x['key'] for x in out['items']]
        require(len(keys)==len(set(keys)) and len(keys)>0,'duplicate or empty item key set')
        for item in out['items']:
            slots=[('policy',item['policy']),('context',item['context'])]
            slots.extend((f'evidence[{i}]',group) for i,group in enumerate(item['evidence']))
            for field,ids in slots:
                for pos,uid in enumerate(ids):
                    to=self.lookup(uid,seen)
                    if uid==to and to is not None:continue
                    at=dict(key=item['key'],slot=field,position=pos,original=uid)
                    if to is None:
                        pending.add(item['key'])
                        stops.append(dict(at,reason='unread' if uid in self.seals else 'unknown'))
                        continue
                    fid=uid if uid in self.proof else to
                    ids[pos]=to
                    edits.append(dict(at,resolved=to,source=fid,proof=deepcopy(self.proof[fid])))
        return out,dict(seen=sorted(seen),edits=edits,blocks=stops,held_keys=sorted(pending),
                 intact_keys=[k for k in keys if k not in pending],may_compile=not stops)
