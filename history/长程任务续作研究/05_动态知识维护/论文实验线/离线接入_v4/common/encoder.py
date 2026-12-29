"""Pinned local CPU Contriever, mean pooling on the attention mask, explicit source spans."""
from pathlib import Path
import bisect,math,os,sys
from .util import ROOT,require,timing,elapsed,digest
from .prepare_public import checkfile,MODEL,PIN
import json
class Encoder:
    def __init__(self,threads=4,batch=24):
        import torch
        from transformers import AutoTokenizer,AutoModel
        self.torch=torch;self.batch=batch
        manifest=json.loads(PIN.read_bytes())
        require(manifest['sha']=='abe8c1493371369031bcb1e02acb754cf4e162fa','revision changed')
        used=[r for r in manifest['files'] if r['rfilename'] not in ('.gitattributes','README.md')]
        require(len(used)==6 and all(checkfile(MODEL/r['rfilename'],r) for r in used),'model file digest')
        require({p.name for p in MODEL.iterdir()}=={r['rfilename'] for r in used},'unexpected model material')
        torch.set_num_threads(threads)
        torch.use_deterministic_algorithms(True)
        t=timing()
        self.tok=AutoTokenizer.from_pretrained(str(MODEL),local_files_only=True,trust_remote_code=False,use_fast=True,model_max_length=512)
        self.model,info=AutoModel.from_pretrained(str(MODEL),local_files_only=True,trust_remote_code=False,weights_only=True,
            attn_implementation='eager',output_loading_info=True)
        require(not any(info.values()), info)
        self.model=self.model.float().eval().cpu()
        require(self.tok.is_fast and len(self.tok)==30522 and self.model.config.hidden_size==768 and self.model.config.max_position_embeddings==512,'model config')
        self.meta=dict(rev=manifest['sha'],model=manifest['model'],cpu_threads=torch.get_num_threads(),batch=batch,
            dtype=str(next(self.model.parameters()).dtype),inference='attention-mask mean, L2',
            parameters=sum(x.numel() for x in self.model.parameters()),training=self.model.training,load_ms=elapsed(t),loading_info=info)
        self.fingerprint=digest(dict(meta={k:v for k,v in self.meta.items() if k!="load_ms"},implementation=digest(Path(__file__).read_bytes())))
        self.stats={'batches':0,'strings':0,'wordpieces':0,'encode_ms':0.0}
    def chunks(self,text,size=256,overlap=32):
        require(type(text) is str and type(size) is int and 0<=overlap<size<=510,'chunk bounds')
        if not text or not text.strip():return []
        raw=self.tok(text,add_special_tokens=False,return_offsets_mapping=True,truncation=False,verbose=False)
        spans=raw['offset_mapping']
        if not spans:return []
        # Do not break words into orphaned wordpieces near the boundary.
        breaks=[i+1 for i,c in enumerate(text) if c=='\n']
        word=raw.word_ids();out=[];start=0
        while start<len(spans):
            end=min(start+size,len(spans))
            if end<len(spans):
                while end>start+1 and word[end]==word[end-1]:end-=1
                if end==start+1 and word[end]==word[end-1]:end=min(start+size,len(spans))
            lo=spans[start][0];hi=spans[end-1][1]
            body=text[lo:hi]
            require(hi>lo,'empty tokenizer span')
            out.append((body,1+bisect.bisect_right(breaks,lo),1+bisect.bisect_right(breaks,hi-1)))
            if end==len(spans):break
            nxt=max(start+1,end-overlap)
            while nxt>start+1 and word[nxt]==word[nxt-1]:nxt-=1
            if nxt==start+1 and word[nxt]==word[nxt-1]:nxt=end
            start=nxt
        return out
    def encode(self,texts):
        require(isinstance(texts,(list,tuple)) and all(isinstance(x,str) and x.strip() for x in texts),'bad text')
        if not texts:return []
        torch=self.torch;t=timing();out=[]
        for j in range(0,len(texts),self.batch):
            sub=list(texts[j:j+self.batch])
            inputs=self.tok(sub,padding=True,truncation=False,return_tensors='pt',verbose=False)
            require(inputs['input_ids'].shape[1]<=512,'long text requires explicit chunking')
            with torch.inference_mode():
                states=self.model(**inputs).last_hidden_state
                mask=inputs['attention_mask'].unsqueeze(-1).to(states.dtype)
                pooled=(states*mask).sum(1)/mask.sum(1).clamp(min=1)
                normalized=torch.nn.functional.normalize(pooled,p=2,dim=1)
                require(torch.isfinite(normalized).all().item(),'invalid embedding')
                out.extend(normalized.tolist())
            self.stats['batches']+=1;self.stats['strings']+=len(sub)
            self.stats['wordpieces']+=int(inputs['attention_mask'].sum())
        self.stats['encode_ms']=round(self.stats['encode_ms']+elapsed(t),3)
        return out
    def identity(self):return dict(self.meta)
def dot(x,y):return math.fsum(a*b for a,b in zip(x,y,strict=True))
