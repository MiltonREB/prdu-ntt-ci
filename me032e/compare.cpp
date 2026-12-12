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
extern "C" {
decltype(me032_auto) b_auto,c_auto,d_auto;
decltype(me032_poly) b_poly,c_poly,b_cross,c_cross,d_poly,d_cross;
decltype(me032_release) d_release;
size_t d_cache_bytes() noexcept;
unsigned me032_last_engine() noexcept;
size_t me032_cache_bytes() noexcept;
}
struct Engine{
 decltype(&me032_auto) ac;
 decltype(&me032_poly) bin[2];
 void call(Data& d,int op)const{
    unsigned route=0;
    size_t n=d.a.size(),c=d.o.size();
    int rc=op?bin[op-1](d.a.data(),n,d.b.data(),n,d.o.data(),c,1,1,&route)
             :ac(d.a.data(),n,d.o.data(),c,1,1,&route);
    assert(!rc && route==321u+op);
 }
};
int main(){
 const Engine e[]={{b_auto,{b_poly,b_cross}},{c_auto,{c_poly,c_cross}},{d_auto,{d_poly,d_cross}},{me032_auto,{me032_poly,me032_cross}}};
 size_t checked=0,coeff=0,peak=0,peakE=0;
 int orders[4][4]={{0,1,3,2},{1,2,0,3},{2,3,1,0},{3,0,2,1}};
 puts("profile,op,seed,round,B_ns,C_ns,D_ns,E_ns");
 for(int seed=0;seed<100;seed++){
    std::mt19937 gen(320400+seed);
    std::vector<Data> data;
    for(int n:{256,512,1024,2048,4096}) data.emplace_back(n,gen);
    int fixed=seed%5,tail=(fixed+1)%5;
    std::vector<int> mix={0,1,2,3,4};
    do{std::shuffle(mix.begin(),mix.end(),gen);}while(mix.front()==fixed||mix.back()==tail);
    std::vector<int> seq[3];
    seq[0].assign(10,fixed);
    seq[1]=mix;seq[1].insert(seq[1].end(),mix.begin(),mix.end());
    seq[2].assign(8,fixed);seq[2].insert(seq[2].end(),mix.begin(),mix.end());seq[2].insert(seq[2].end(),8,tail);
    for(int op=0;op<3;op++){
      std::vector<V> refs;
      for(auto& d:data){e[0].call(d,op);refs.push_back(d.o);}
      for(int p=0;p<3;p++){
        d_release();me032_release();assert(!me032_cache_bytes()&&!me032_last_engine());
        int step=0;
        for(auto idx:seq[p]){
            auto& d=data[idx];auto a=d.a,b=d.b;
            std::fill(d.o.begin(),d.o.end(),INT64_MIN);
            e[2].call(d,op);
            bool useC=op==0 || (p==1 && step>0) || (p==2 && step>=8 && step<16);
            assert(me032_last_engine()==(useC?2u:1u));
            assert(d.o==refs[idx] && d.a==a && d.b==b);
            peak=std::max(peak,d_cache_bytes());
            std::fill(d.o.begin(),d.o.end(),INT64_MIN);
            e[3].call(d,op);
            assert(d.o==refs[idx] && d.a==a && d.b==b);
            peakE=std::max(peakE,me032_cache_bytes());
            step++;checked++;coeff+=d.o.size();
        }
        for(int round=0;round<8;round++){
          double ns[4];
          for(int id:orders[(seed+round)%4]){
            d_release();me032_release();
            // Warm up the fixed or cyclic workload. For a phase change,
            // start in the already stable initial phase.
            if(p==2)e[id].call(data[fixed],op);
            else for(int idx:seq[p])e[id].call(data[idx],op);
            auto start=std::chrono::steady_clock::now();
            for(int idx:seq[p])e[id].call(data[idx],op);
            ns[id]=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count()/seq[p].size();
            assert(data[seq[p].back()].o==refs[seq[p].back()]);
          }
          printf("%s,%s,%d,%d,%.2f,%.2f,%.2f,%.2f\n",p==0?"fixed":p==1?"mixed":"phase",op==0?"auto":op==1?"poly":"cross",320400+seed,round,ns[0],ns[1],ns[2],ns[3]);
        }
      }
    }
 }
 d_release();me032_release();assert(!me032_cache_bytes() && !d_cache_bytes() && peak==262128 && peakE==131064);
 fprintf(stderr,"PASS decisions=%zu coefficients=%zu D_bytes=%zu E_bytes=%zu released=%zu\n",checked,coeff,peak,peakE,me032_cache_bytes());
}
