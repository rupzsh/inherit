"""Session-first ranking using the existing adaptive index and embedding model."""
from itertools import chain
from engine import Memory, terms, np

class SessionMemory(Memory):
    def rank(self,question,adaptive=True,*,events=False):
        if not self.ptr: raise ValueError("closed index")
        ids=np.asarray(self.ids,dtype=np.int32)
        cleaned=' '.join(terms(question)) or question
        q=self.rt.vectors([question,cleaned])
        # Two vector scans, no new passage embeddings or model weights.
        a=self.vectors@q[0]
        b=self.vectors@q[1]
        words=self.lexical(question,adaptive)
        words*=.10/max(float(words.max()),1e-8)
        def peak(v):
            peaks=np.zeros(len(self.dates),dtype='f')
            np.maximum.at(peaks,ids,v)
            return peaks
        user=self.boost>1
        summary=.25*(peak(a)+peak(b)+peak(a*user)+peak(b*user))+peak(words)
        local=(.5*(a+b)+words)*self.boost
        order=np.argsort(-local,kind='stable')
        # Vectorized best passage per session, preserving original tie order.
        first=np.full(len(self.dates),len(ids),dtype=np.int32)
        np.minimum.at(first,ids[order],np.arange(len(order),dtype=np.int32))
        ranked=np.argsort(-summary,kind='stable')
        if events:
            from assertion import source_rank
            ranked=source_rank(self,question,ranked,summary,ids,user,local)
        return ranked,first,order,local

    def search_sessions(self,question,budget=2200,adaptive=True,*,diagnostics=None,events=False):
        ranked,first,order,local=self.rank(question,adaptive,events=events)
        if diagnostics is not None:
            diagnostics.extend((ranked+1).tolist())
        best=first[ranked]
        lead=order[best[best<len(order)][:10]]
        selected=set(lead)
        rows=[]
        counts={}
        tokens=0
        for i in chain(lead,(j for j in order if j not in selected)):
            if len(rows)>=30 or tokens>=budget:break
            sid=self.ids[i]
            if counts.get(sid,0)>=4 or local[i]<=0:continue
            text=f'[{self.dates[sid]}] {self.roles[i]}: {self.text[i]}\n'
            n=len(self.rt.encoding.encode_ordinary(text))
            if tokens+n>budget:break
            rows.append((sid+1,text))
            tokens+=n
            counts[sid]=counts.get(sid,0)+1
        return rows,tokens
