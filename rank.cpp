// BM25 posting lists. Cold entries alternate delta-coded chunk IDs and counts.
// Promote the most recently reused lists, evicting by byte-limited LRU.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <list>
#include <string>
#include <sstream>
#include <unordered_map>
#include <vector>
using namespace std;
using U=uint32_t;
struct Pair { U id,tf; };
using Bytes=vector<unsigned char>;
void put(Bytes& b,U x){
    while(x>=128){b.push_back((x&127)|128); x>>=7;}
    b.push_back(x);
}
U get(const unsigned char*& p){
    U x=0,shift=0,b;
    do {b=*p++;x|=(b&127)<<shift;shift+=7;}while(b&128);
    return x;
}
struct Posting {
    Bytes cold;
    vector<Pair> hot;
    U last=0,df=0,hits=0;
    bool unit=true;
    list<Posting*>::iterator location;
    void add(U id,U tf){
        put(cold,id-last);put(cold,tf);last=id;++df;unit &= tf==1;
    }
    void seal(){
        if(!unit)return;
        Bytes packed;
        packed.reserve(cold.size()-df);
        auto p=cold.data();
        for(U i=0;i<df;++i){
            auto start=p;
            while(*p++&128){}
            packed.insert(packed.end(),start,p);
            ++p; // tf is exactly 1 and its varint occupies one byte
        }
        cold.swap(packed);
    }
    template<class F> void decode(F f) const {
        auto p=cold.data(); U id=0;
        if(unit){for(U i=0;i<df;++i){id+=get(p);f(id,1);}}
        else {for(U i=0;i<df;++i){id+=get(p);U tf=get(p);f(id,tf);}}
    }
};
struct Ranker {
    unordered_map<string,Posting> index;
    vector<float> length;
    double total=0;
    list<Posting*> lru;
    size_t used=0,budget=0,coldsize=0,promotions=0,evictions=0;
    void add(const char* text){
        unordered_map<string,U> freq;
        istringstream in(text); string word; U n=0;
        while(in>>word){++freq[word];++n;}
        for(auto &v:freq){
            auto &l=index[v.first];
            size_t old=l.cold.size();
            l.add(length.size(),v.second);
            coldsize+=l.cold.size()-old;
        }
        length.push_back(n);total+=n;
    }
    void touch(Posting& l){
        if(!l.hot.empty()){lru.splice(lru.begin(),lru,l.location);return;}
        size_t size=sizeof(Pair)*size_t(l.df);
        if(++l.hits<2 || size>budget)return;
        while(used+size>budget){
            Posting* v=lru.back();lru.pop_back();
            used-=sizeof(Pair)*v->hot.size();
            vector<Pair>().swap(v->hot);v->hits=0;++evictions;
        }
        l.hot.reserve(l.df);
        l.decode([&](U id,U tf){l.hot.push_back({id,tf});});
        lru.push_front(&l); l.location=lru.begin();used+=size;++promotions;
    }
    void query(const char* q,float* out,bool adaptive){
        string term; istringstream input(q);
        double avg=max(1.,total/max(size_t(1),length.size()));
        while(input>>term){
            auto it=index.find(term);if(it==index.end())continue;
            Posting& l=it->second;
            if(adaptive)touch(l);
            double weight=log((length.size()+1.)/(l.df+.5));
            auto score=[&](U id,U tf){
                out[id]+=weight*(2.2*tf)/(tf+1.2*(.25+.75*length[id]/avg));
            };
            if(adaptive&&!l.hot.empty())for(auto p:l.hot)score(p.id,p.tf);
            else l.decode(score);
        }
    }
};
extern "C"{
Ranker* build(const char** texts,size_t n,size_t cap){
    auto x=new Ranker();
    for(size_t i=0;i<n;i++)x->add(texts[i]);
    x->coldsize=0;
    for(auto& v:x->index){v.second.seal();x->coldsize+=v.second.cold.size();}
    x->budget=cap;return x;
}
void destroy(Ranker* x){delete x;}
void lookup(Ranker* x,const char* q,float* out,int adaptive){x->query(q,out,adaptive);}
void counters(Ranker* x,uint64_t* p){
    p[0]=x->coldsize;p[1]=x->used;p[2]=x->promotions;p[3]=x->evictions;
}
}
