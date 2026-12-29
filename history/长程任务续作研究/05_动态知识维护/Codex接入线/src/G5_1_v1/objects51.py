"""Scoped object hints and field checks. They cannot mint a factual approval."""
import csv
from copy import deepcopy
import re
from local14 import require,fp

class Objects51:
    def _check_catalog(self):
        versions={e['version']:e for e in self._log14}
        for scope,h in self.catalog.items():
            for step,s in enumerate(h,1):
                e=versions[s['version']]
                require(e['path']==s['source'] and s['epoch']==step and e['role']=='source','bad snapshot pointer')
        for file,l in self.links51.items():
            require(self._heads[file]['version']==l['version'] and
                    1<=l['epoch']<=len(self.catalog[l['scope']]),'bad document pointer')

    def publish_table(self,scope,epoch,source,*,key,fields,header=1,delimiter='\t',complete=False):
        """Accept a single-line-per-record source with an explicit feed contract."""
        h=self.catalog.get(scope,[])
        require(scope and type(epoch) is int and epoch==len(h)+1 and type(complete) is bool,
                'invalid sequence')
        require(source in self._current14 and self._heads[source]['role']=='source','not an original')
        version=self._heads[source]['version']
        spec=[key,list(fields),header,delimiter]
        require(not h or spec==h[-1]['spec'],'schema changed')
        require(header>0 and fields and key not in fields and len(set(fields))==len(fields),'invalid fields')
        lines=self._body14(source).splitlines()
        def parse(line):return next(csv.reader([line],delimiter=delimiter,strict=True))
        cols=parse(lines[header-1])
        require(len(cols)==len(set(cols)) and set([key,*fields])<=set(cols),'missing field')
        rows={}
        for i,line in enumerate(lines[header:],header+1):
            if not line.strip():continue
            row=dict(zip(cols,parse(line),strict=True))
            obj=row[key]
            require(obj.strip() and obj==obj.strip(),'empty or padded id')
            rows.setdefault(obj,[]).append([i,[row[k] for k in fields]])
        self.catalog.setdefault(scope,[]).append(dict(source=source,version=version,epoch=epoch,
                                                       complete=complete,spec=spec,rows=rows))

    def _tip_table(self,scope):
        s=self.catalog[scope][-1]
        p=s['source']
        require(p in self._current14 and self._heads[p]['version']==s['version'],'republish changed table')
        if hasattr(self._bytes14,'verify_load'):self._bytes14.verify_load(self._heads[p]['body'])
        return s

    @staticmethod
    def _locate(table,key):
        rows=table['rows'].get(key,[])
        state=('unique' if len(rows)==1 else 'ambiguous' if rows else
               'unlisted' if table['complete'] else 'unknown')
        return {'state':state,'source':table['source'],'version':table['version'],'epoch':table['epoch'],
                'rows':deepcopy(rows)}

    def attach_document(self,path,scope,decode):
        """Decoder may extract observed identifiers/fields, but is never given a target answer."""
        require(path in self._current14 and self._heads[path]['role']=='result','unavailable document')
        s=self._tip_table(scope);fields=s['spec'][1]
        rows=[]
        for lineno,line in enumerate(self._body14(path).splitlines(),1):
            for key,observed,qualifier in decode(line):
                require(key and set(observed)<=set(fields),'unmapped field')
                hit=self._locate(s,key)
                checks={}
                if hit['state']=='unique':
                    values=dict(zip(fields,hit['rows'][0][1],strict=True))
                    checks={k:(v==values[k]) for k,v in observed.items()}
                rows.append(dict(object=key,line=lineno,observed=observed,qualifier=qualifier,
                     checks=checks,evidence=hit,can_authorize=False))
        self.links51[path]=dict(version=self._heads[path]['version'],scope=scope,epoch=s['epoch'],items=deepcopy(rows))
        self.unmapped.pop(path,None)
        return rows
    def object_review(self,path):
        """Compare against the last attested document epoch; reading never clears a warning."""
        bound=self.links51[path]
        require(self._heads[path]['version']==bound['version'] and path in self._current14,'stale document')
        table=self._tip_table(bound['scope']);out=[]
        for row in bound['items']:
            k=row['object'];new=self._locate(table,k);prev=row['evidence']
            fields=table['spec'][1]
            names=[]
            if new['state']=='unique' and prev['state']=='unique':
                names=[f for f,a,b in zip(fields,prev['rows'][0][1],new['rows'][0][1],strict=True) if a!=b]
            if new['state']!=prev['state'] or new['state'] in ('unknown','ambiguous') or names:
                out.append(dict(object=k,line=row['line'],before=deepcopy(prev),after=new,
                                changed=names,can_authorize=False))
        return out

    def object_pending(self,path):
        """Intake uncertainty is independent of subsequent source changes."""
        require(self._heads[path]['version']==self.links51[path]['version'] and
                path in self._current14,'stale document')
        out=[]
        for item in self.links51[path]['items']:
            state=item['evidence']['state']
            if state!='unique':reason=state
            elif False in item['checks'].values():reason='mismatch'
            elif not item['checks'] or item['qualifier'] in ('暂停','待核','qualified'):reason='interpretation'
            else:continue
            out.append(dict(object=item['object'],line=item['line'],reason=reason,can_authorize=False))
        return out

    def trace_hint(self,path,key):
        bound=self.links51[path]
        require(self._heads[path]['version']==bound['version'],'stale binding')
        return dict(cited=deepcopy([i for i in bound['items'] if i['object']==key]),
                    latest=self._locate(self._tip_table(bound['scope']),key),
                    needs_review=any(i['object']==key for i in self.object_review(path)+self.object_pending(path)),can_authorize=False)

    def record_edit(self,path,edit,*,base=None,seen=(),claims=(),scope=None,decoder=None):
        # Keep the unmodified editor semantics. Domain recognition can only propose checks.
        require((scope is None)==(decoder is None),'incomplete decoder')
        if scope is not None:
            require(callable(decoder),'missing decoder')
            self._tip_table(scope)
        result=super().record_edit(path,edit,base=base,seen=seen,claims=claims)
        if scope is not None and edit['mode']!='clear':
            self.unmapped[path]=scope
            self.links51.pop(path,None)
            result['objects']=self.attach_document(path,scope,decoder)
        return result
    def next_checks(self,*args,**kwargs):
        out=super().next_checks(*args,**kwargs)
        if self.links51 or self.unmapped:
            tasks={}
            pending={p:[dict(reason='unmapped',scope=s,can_authorize=False)] for p,s in self.unmapped.items()}
            for path in sorted(self.links51):
                try:
                    changes=self.object_review(path)
                    if changes:tasks[path]=changes
                    review=self.object_pending(path)
                    if review:pending[path]=review
                except ValueError:
                    tasks[path]=[dict(state='recheck-source-or-document',can_authorize=False)]
            out['object_reviews']=tasks
            out['object_pending']=pending
        return out
