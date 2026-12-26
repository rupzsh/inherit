"""Conservative speaker-evidence prior for autobiographical questions.

Reweights top candidates based on user statements, never answer keys,
document IDs, data-source labels, assistant guesses or generated summaries.
"""
import re
import numpy as np
_AUTO=re.compile(r"\b(?:i|i'm|i've|my|mine|me|our|we)\b",re.I)
_ANCHOR=re.compile(r"\b(?:i|we)(?:['’]ve|['’]m|['’]d|['’]re| +have| +was| +had| +am| +did| +use| +own| +bought| +took| +got| +saw| +went| +spent| +made| +paid| +\w{3,}ed)\b|\b(?:my|our)\b[^.!?]{1,50}\b(?:is|are|was|were|will|has|have|had|cost|took|lasted|\w{3,}ed)\b",re.I)
_PLANNING=re.compile(r"\b(?:looking|planning|thinking|trying|wondering|hoping|going) (?:to|about|for|if)\b",re.I)
_SPLIT=re.compile(r"[^.?!;\n]+(?:[.?!;\n]|$)")
_TIME=re.compile(r"\b(?:recently|yesterday|last|since|ago|earlier|currently|just|already|today|before|after|started|finished)\b|\b\d+\b",re.I)

def statement_weight(text):
    if not _AUTO.search(text):return -1.
    weight=0.
    for part in _SPLIT.findall(text):
        if part.endswith('?') or not _AUTO.search(part):continue
        for m in _ANCHOR.finditer(part):
            window=part[m.end():m.end()+33].strip()
            if _PLANNING.match(window):continue
            weight=max(weight,1. if _TIME.search(part) else .65)
    return weight

def source_rank(mem,query,ranked,summary,ids,user,local):
    if not _AUTO.search(query):return ranked
    pool=ranked[:24]
    # Only evaluate the most relevant user passage within each candidate.
    peak=np.full(len(summary),-np.inf,dtype='f')
    np.maximum.at(peak,ids[user],local[user])
    which=np.flatnonzero(user & (local==peak[ids]))
    lead=dict(zip(ids[which],which))
    priors=np.asarray([statement_weight(mem.text[lead[k]]) if k in lead else -1.
                       for k in pool], dtype='f')
    # Relevance must remain close. Never filter a source or admit a new one.
    adjusted=summary[pool]+.055*priors
    return np.concatenate((pool[np.argsort(-adjusted,kind='stable')],ranked[len(pool):]))
