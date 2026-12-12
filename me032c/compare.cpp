#include "me032.h"
#include <dlfcn.h>
#include <vector>
#include <cassert>
#include <random>
#include <algorithm>
#include <cstdio>
#include <chrono>
using V=std::vector<int64_t>;
struct Data{
 V a,b,o;
 Data(int n,std::mt19937& gen):a(n),b(n),o(2*n-1){
   for(auto v:{&a,&b})for(auto& x:*v)x=int(gen()%61)-30;
 }
};
struct Engine{
 void* h;
 decltype(&me032_auto) ac;
 decltype(&me032_poly) bin[2];
 decltype(&me032_release) clear;
 size_t (*bytes)();
 Engine(const char* path){
    h=dlopen(path,RTLD_NOW|RTLD_LOCAL);
    if(!h){fprintf(stderr,"%s\n",dlerror());abort();}
    ac=(decltype(ac))dlsym(h,"me032_auto");
    bin[0]=(decltype(&me032_poly))dlsym(h,"me032_poly");
    bin[1]=(decltype(&me032_cross))dlsym(h,"me032_cross");
    clear=(decltype(clear))dlsym(h,"me032_release");
    bytes=(size_t(*)())dlsym(h,"me032_cache_bytes");
    assert(ac&&bin[0]&&bin[1]&&clear);
 }
 void call(Data& d,int op){
    unsigned route=0;
    size_t n=d.a.size(),c=d.o.size();
    int rc=op?bin[op-1](d.a.data(),n,d.b.data(),n,d.o.data(),c,1,1,&route)
             :ac(d.a.data(),n,d.o.data(),c,1,1,&route);
    assert(!rc && route==321u+op);
 }
};
int main(){
 Engine e[]={Engine("./base.so"),Engine("./libme032.so")};
 assert(e[1].bytes && !e[0].bytes && e[0].ac!=e[1].ac);
 size_t count=0,coeff=0,peak=0;
 puts("profile,op,seed,round,B_ns,C_ns");
 for(int seed=0;seed<100;seed++){
    std::mt19937 gen(320300+seed);
    std::vector<Data> data;
    for(int n:{256,512,1024,2048,4096}) data.emplace_back(n,gen);
    for(int op=0;op<3;op++){
      for(auto& impl:e)impl.clear();
      assert(!e[1].bytes());
      // Cover growth and every ordered pair of NTT extents.
      for(int i=0;i<5;i++)for(int j=0;j<5;j++)for(int idx:{i,j}){
        auto& d=data[idx]; auto a=d.a,b=d.b;
        e[0].call(d,op);auto ref=d.o;
        std::fill(d.o.begin(),d.o.end(),INT64_MIN);
        e[1].call(d,op);
        assert(d.o==ref && d.a==a && d.b==b);
        count++;coeff+=ref.size();
        peak=std::max(peak,e[1].bytes());
      }
      assert(e[1].bytes()==size_t(op?131064:98296));
      int fixed=seed%5;
      for(int profile=0;profile<2;profile++){
        int seq[5]={0,1,2,3,4};
        if(!profile)std::fill(seq,seq+5,fixed);
        else std::shuffle(seq,seq+5,gen);
        for(auto& impl:e){
          impl.clear();
          for(int idx:seq)impl.call(data[idx],op);
        }
        for(int round=0;round<6;round++){
          double ns[2];
          for(int id:{(round+seed)%2,1-(round+seed)%2}){
            auto start=std::chrono::steady_clock::now();
            for(int k=0;k<2;k++)for(int idx:seq)e[id].call(data[idx],op);
            ns[id]=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count()/10;
          }
          printf("%s,%s,%d,%d,%.2f,%.2f\n",profile?"mixed":"fixed",op==0?"auto":op==1?"poly":"cross",320300+seed,round,ns[0],ns[1]);
        }
      }
    }
 }
 e[1].clear();assert(!e[1].bytes());
 fprintf(stderr,"PASS comparisons=%zu coefficients=%zu peak_payload=%zu released=%zu\n",count,coeff,peak,e[1].bytes());
}
