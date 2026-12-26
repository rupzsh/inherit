"""One local, read-only snapshot per history. Call close before replacing it."""
import os
for setting in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[setting]='1'
os.environ['TOKENIZERS_PARALLELISM']='false'
import ctypes as c
import re
from pathlib import Path
import numpy as np
from model2vec import StaticModel
import tiktoken

STOP=set('a an and are as at be been by can did do does for from had has have how i if in is it its many me much my of on or so that the their this to was we were what when where which who why with would you your'.split())
def terms(s):
    return (w for w in re.findall(r'[^\W_]+',s.casefold()) if w not in STOP)

class Runtime:
    def __init__(self,model,library):
        lib=c.CDLL(str(Path(library).resolve()))
        p,n=c.c_void_p,c.c_size_t
        for name,out,args in [('build',p,[c.POINTER(c.c_char_p),n,n]),
                              ('destroy',None,[p]),('lookup',None,[p,c.c_char_p,p,c.c_int]),
                              ('counters',None,[p,p])]:
            f=getattr(lib,name)
            f.argtypes=args
            f.restype=out
        self.lib=lib
        self.model=StaticModel.from_pretrained(str(Path(model).resolve()))
        self.encoding=tiktoken.get_encoding('o200k_base')

    def vectors(self,text):
        a=self.model.encode(text,show_progress_bar=False)
        return a/np.maximum(1e-9,np.linalg.norm(a,axis=1,keepdims=True))

def split_history(sessions):
    for sid,session in enumerate(sessions):
        previous=''
        for turn in session:
            words=turn['content'].split()
            for i in range(0,len(words),112):
                text=' '.join(words[i:i+112])
                # Include a short question with responses to disambiguate short answers.
                if turn['role']=='assistant' and previous:
                    text=previous+' | '+text
                yield sid,turn['role'],text
            previous=' '.join(words[:24]) if turn['role']=='user' else ''

class Memory:
    def __init__(self,rt,sessions,dates,cap=65536):
        self.rt,self.dates=rt,dates
        chunks=list(split_history(sessions))
        if not chunks or len(dates)!=len(sessions) or cap<0:raise ValueError('bad history or cache size')
        self.ids,self.roles,self.text=zip(*chunks)
        self.vectors=rt.vectors(list(self.text))
        self.boost=np.array([1.08 if r=='user' else 1. for r in self.roles],dtype='f')
        strings=[' '.join(terms(s)).encode() for s in self.text]
        self.ptr=rt.lib.build((c.c_char_p*len(strings))(*strings),len(strings),cap)

    def close(self):
        if self.ptr:
            self.rt.lib.destroy(self.ptr)
            self.ptr=None

    def stats(self):
        if not self.ptr:raise ValueError('closed')
        arr=np.zeros(4,dtype='uint64')
        self.rt.lib.counters(self.ptr,arr.ctypes.data)
        return arr.tolist()

    def lexical(self,question,adaptive=True):
        if not self.ptr:raise ValueError('closed')
        scores=np.zeros(len(self.ids),dtype='f')
        q=' '.join(dict.fromkeys(terms(question))).encode()
        self.rt.lib.lookup(self.ptr,q,scores.ctypes.data,int(adaptive))
        return scores

    def search(self,question,mode='hybrid',budget=5000,adaptive=True):
        if mode not in ('hybrid','lexical','semantic'):raise ValueError(mode)
        scores=np.zeros(len(self.ids),dtype='f')
        if mode!='semantic':
            raw=self.lexical(question,adaptive)
            scores+=.52*raw/max(1e-8,raw.max())
        if mode!='lexical':
            sims=self.vectors@self.rt.vectors([question])[0]
            scores+=.48*sims/max(.01,sims.max())
        scores*=self.boost
        order=np.argsort(-scores,kind='stable')
        rows=[]
        consumed=0
        counts={}
        for idx in order:
            sid=self.ids[idx]
            if scores[idx]<=0 or len(rows)==30:break
            if counts.get(sid,0)>=4:continue
            snippet=f'[{self.dates[sid]}] {self.roles[idx]}: {self.text[idx]}\n'
            length=len(self.rt.encoding.encode_ordinary(snippet))
            if consumed+length>budget:break
            rows.append((sid+1,snippet))
            counts[sid]=counts.get(sid,0)+1
            consumed+=length
        return rows,consumed
