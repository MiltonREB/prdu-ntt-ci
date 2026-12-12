#include "me032p_policy.h"
extern "C" int prdu_shared_call(unsigned,unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,IResult*,unsigned,unsigned*);
#include <algorithm>
#include <chrono>
#include <omp.h>
namespace {
struct Learn {
    size_t n,count;
    unsigned op,workers,step,block;
    double time[2][3];
};
thread_local Learn state{};
}
extern "C" void prdu_p_reset(){state=Learn{};}
extern "C" int prdu_p_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    if(mode>2 || (workers!=1 && workers!=2 && workers!=4))return 1;
    if(mode==PRDU_MEMORY || workers==1 || n<65536 || n>4194304 || !count || count>65536 ||
       op>2 || omp_in_parallel() || omp_get_num_procs()<2)
        return me032n_batch(op,n,count,a,b,out,rows,mode==PRDU_MEMORY?1:workers,used);
    if(mode==PRDU_BALANCED && count>=3 && count<8)workers=2;
    if(mode==PRDU_SPEED && count>=8)
        return me032n_batch(op,n,count,a,b,out,rows,workers,used);
    if(state.n!=n || state.count!=count || state.op!=op || state.workers!=workers)
        state=Learn{n,count,op,workers,0,0,{}};
    // Skip the first call when comparing blocks to exclude the plan creation.
    unsigned k=state.step;
    unsigned id=k==0 ? (count<=3) : ((k-1)^((k-1)>>1))&1u;
    unsigned block=state.block?state.block:(id?16384:4096);
    auto start=std::chrono::steady_clock::now();
    int rc=prdu_shared_call(block,op,n,count,a,b,out,rows,workers,used);
    if(!rc && !state.block){
        if(k)state.time[id][(k-1)/2]=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count();
        if(++state.step==7){
            for(auto& v:state.time)std::sort(v,v+3);
            state.block=state.time[1][1]<state.time[0][1]*0.98?16384:4096;
        }
    }
    return rc;
}
