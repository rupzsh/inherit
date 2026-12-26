"""Opt-in context packing for the frozen integrated ranker."""
import re
from collections import defaultdict
from session_rank import SessionMemory
from engine import terms
from assertion import statement_weight

def keywords(text):
    return {w.removesuffix('s') for w in terms(text) if len(w)>3}

def features(chunks):
    """Precompute user vocabulary and factual signals for one immutable snapshot."""
    out=defaultdict(list)
    for i,(sid,role,text) in enumerate(chunks):
        if role=='user':
            prior=.18+.20*statement_weight(text)+.06*bool(re.search(r'\d',text))
            out[sid].append((i,keywords(text),prior))
        else:
            out[sid].append((i,None,-.08 if role=='assistant' else 0))
    return out

def pack(question, dates, chunks, ranked, scores, enc, budget=1200, rescue=True, *, indexed=None):
    """Return (one-based session, passage) pairs. Each passage preserves source attribution."""
    if budget<=0:return [],0
    pool={int(i):[] for i in ranked[:12]}
    query=keywords(question)
    focus=defaultdict(set)
    if indexed is None:indexed=features(chunks)
    signals={}
    for sid in pool:
        for i,vocab,prior in indexed.get(sid,()):
            matches=query & vocab if vocab else set()
            focus[sid].update(matches)
            signals[i]=(matches,prior)
            pool[sid].append(i)
    order=[s for s in pool if pool[s]]
    chosen=order[:5]
    # Only promote a repeated user topic missing entirely from the first five.
    if rescue and len(order)>5:
        covered=set().union(*(focus[s] for s in chosen))
        counts=defaultdict(int)
        for sid in order:
            for w in focus[sid]:counts[w]+=1
        for sid in order[5:]:
            missing={w for w in focus[sid]-covered if counts[w]==1 and len(w)>=5}
            if missing and sum(bool(missing & signals[i][0]) for i in pool[sid]
                               if chunks[i][1]=='user')>=2:
                chosen[-1]=sid
                break
    # Preserve one lead per source, then compete for residual space.
    lead=[max(pool[s],key=lambda i:scores[i]) for s in chosen]
    seen=set()
    rows=[]
    used=0
    n=defaultdict(int)
    def emit(i):
        nonlocal used
        sid,role,text=chunks[i]
        key=(sid,role,text.casefold())
        if key in seen or n[sid]>=6:return
        if budget-used<16:return
        passage=f'[{dates[sid]}] {role}: {text}\n'
        tok=enc.encode_ordinary(passage)
        if len(tok)>440:
            passage=enc.decode_bytes(tok[:440]).decode('utf8','ignore')
            tok=enc.encode_ordinary(passage)
        if used+len(tok)>budget or len(tok)>440:return
        seen.add(key)
        used+=len(tok)
        n[sid]+=1
        rows.append((sid+1,passage))
    for i in lead:emit(i)
    extra=[]
    for rank,s in enumerate(chosen):
        for i in pool[s]:
            if i in lead:continue
            matches,prior=signals[i]
            # Prioritize repeats of specific terms that other conversations lack.
            unique=any(len(w)>=5 and sum(w in focus[k] for k in order)==1 for w in matches)
            score=float(scores[i])+.12/(1+rank)+.04*min(3,len(matches))+prior+.32*unique
            extra.append((-score,i))
    for _,i in sorted(extra):
        if budget-used<12:break
        emit(i)
    return rows,used

class EvidenceMemory(SessionMemory):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.chunks=tuple(zip(self.ids,self.roles,self.text))
        self.indexed=features(self.chunks)

    def search_evidence(self,question,budget=1200,adaptive=True,*,rescue=True):
        ranking,_,_,scores=self.rank(question,adaptive,events=True)
        return pack(question,self.dates,self.chunks,
                    ranking,scores,self.rt.encoding,budget,rescue,indexed=self.indexed)
