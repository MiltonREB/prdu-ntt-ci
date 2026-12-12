#include "me032l.h"
#include "me032j.h"
#include <algorithm>
#include <chrono>
#include <cpuid.h>
#include <cstring>
namespace {
struct State {
    size_t n=0;
    int choice=0,step=0,remaining=0;
    bool trained=false;
    double time[2]{},gain[8]{};
};
thread_local State s;
using Clock=std::chrono::steady_clock;
uint64_t hash64(const void* data,size_t n){
    auto p=static_cast<const unsigned char*>(data);
    uint64_t h=14695981039346656037ull;
    for(size_t i=0;i<n;i++)h=(h^p[i])*1099511628211ull;
    return h;
}
uint64_t cpu(){
    unsigned a,b,c,d,id[5]{};
    __cpuid(0,a,b,c,d);id[0]=b;id[1]=c;id[2]=d;
    __cpuid(1,a,b,c,d);id[3]=a;id[4]=me032j_backend(1,1024);
    return hash64(id,sizeof id);
}
void pack(unsigned char* dst,size_t n,int choice){
    uint64_t data[8]={0x4c30333201ull,cpu(),n,uint64_t(choice)};
    static_assert(sizeof(BUILD_KEY)==65);
    memcpy(data+4,BUILD_KEY,24);
    data[7]=hash64(data,56);
    memcpy(dst,data,64);
}
bool restore(const unsigned char* src,size_t n){
    if(!src)return false;
    unsigned char expected[64];
    for(int i=0;i<=1;i++){
        pack(expected,n,i);
        if(!memcmp(expected,src,64)){
            s.choice=i;s.trained=true;s.remaining=512;return true;
        }
    }
    return false;
}
void observe(int id,double ns){
    s.time[id]=ns;
    ++s.step;
    if(s.step<=2 || s.step%2)return;
    s.gain[s.step/2-2]=s.time[0]>0?1-s.time[1]/s.time[0]:0;
    if(s.step==18){
        std::sort(s.gain,s.gain+8);
        s.choice=s.gain[2]>0 && s.gain[3]+s.gain[4]>=0.06;
        s.trained=true;s.remaining=512;s.step=0;
    }
}
}
extern "C" int me032l_begin(size_t n,size_t expected,const unsigned char* record){
    s=State{};
    if(!n||n>4194304)return -1;
    if(n<256 || n>262144 || (n&(n-1)) || !me032i_backend())return 0;
    s.n=n;
    if(restore(record,n))return 2;
    if(expected<256)return 0;
    s.choice=-1;return 1;
}
extern "C" int me032l_choice(){return s.choice;}
extern "C" int me032l_export(unsigned char* dst){
    if(!dst || !s.trained || s.choice<0)return 0;
    pack(dst,s.n,s.choice);return 1;
}
extern "C" int me032l_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    if(op!=1 || n!=s.n || count!=1 || workers!=1 || (!s.trained && s.choice==0))
        return me032i_batch(op,n,count,a,b,out,rows,workers,used);
    if(s.choice>=0 && !s.remaining){s.choice=-1;s.step=0;}
    const bool learn=s.choice<0;
    const int id=learn?((s.step^(s.step>>1))&1):s.choice;
    auto fn=id?me032j_batch:me032i_batch;
    auto t=learn?Clock::now():Clock::time_point{};
    int rc=fn(op,n,count,a,b,out,rows,workers,used);
    if(!rc && rows->route==322){
        if(learn)observe(id,std::chrono::duration<double,std::nano>(Clock::now()-t).count());
        else --s.remaining;
    }
    return rc;
}
