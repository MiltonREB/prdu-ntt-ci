#include "me032m.h"
#include <algorithm>
#include <chrono>
#include <omp.h>
#include <cstdlib>
#include <strings.h>
extern "C" size_t m_g_workspace(int);
extern "C" size_t m_p_workspace(int);
extern "C" size_t m_k_workspace(int);
namespace {
struct Policy {
 size_t n=0,count=0;
 unsigned op=0,limit=0,step=0,chosen=0;
 double times[3][5]{};
};
thread_local Policy s;
thread_local bool learning=false;
// Read at library initialization, matching the OpenMP startup configuration.
const bool passive=[]{
    const char* policy=std::getenv("OMP_WAIT_POLICY");
    return policy && !strcasecmp(policy,"passive") && !std::getenv("GOMP_SPINCOUNT");
}();
}
extern "C" void me032m_reset(){s=Policy{};learning=false;}
extern "C" void me032m_learn(){me032m_reset();learning=true;}
extern "C" unsigned me032m_selected(){return s.chosen;}
extern "C" size_t me032m_workspace(unsigned workers,int release){
 if((workers!=1 && workers!=2 && workers!=4)||omp_in_parallel())return SIZE_MAX;
 size_t total=0;
 #pragma omp parallel num_threads(workers) reduction(+:total)
 {
   total+=m_g_workspace(release)+m_p_workspace(release)+m_k_workspace(release);
   if(release)me032m_reset();
 }
 return total;
}
extern "C" int me032m_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
 if(!learning){
    if(passive && count==8 && n==256 && (workers==2 || workers==4) && me032i_backend())workers=1;
    return me032l_batch(op,n,count,a,b,out,rows,workers,used);
 }
 if(count<4 || n<256 || n>4194304 || count>65536 || op>2 ||
    (workers!=2 && workers!=4) || n*count<2048 || omp_in_parallel())
    return me032l_batch(op,n,count,a,b,out,rows,workers,used);
 int avail=omp_get_num_procs();
 if(avail<2)return me032l_batch(op,n,count,a,b,out,rows,workers,used);
 unsigned options=(workers==4 && avail>=4 && count>=8 && count*n>=16384)?3:2;
 if(s.n!=n || s.count!=count || s.op!=op || s.limit!=options){
    s=Policy{};s.n=n;s.count=count;s.op=op;s.limit=options;
 }
 if(s.chosen)return me032l_batch(op,n,count,a,b,out,rows,s.chosen,used);
 unsigned round=s.step/options,id=(s.step+round)%options;
 auto t=std::chrono::steady_clock::now();
 int rc=me032l_batch(op,n,count,a,b,out,rows,1u<<id,used);
 if(rc)return rc;
 double dt=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-t).count();
 if(*used!=(1u<<id)){me032m_reset();return 0;}
 if(round)s.times[id][round-1]=dt;
 if(++s.step==6*options){
    double best=0;
    for(unsigned j=0;j<options;j++){
        auto v=s.times[j];std::sort(v,v+5);
        if(!j || v[2]<best*0.97){best=v[2];s.chosen=1u<<j;}
    }
 }
 return 0;
}
