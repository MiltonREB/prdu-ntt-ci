#include "me032t.h"
#include "me032p_policy.h"
#define T_PARAMS unsigned op,size_t n,size_t count,const int64_t* x,const int64_t* y,int64_t* z,GResult* result,unsigned cap,unsigned* used
#define T_ARGS op,n,count,x,y,z,result,cap,used
extern "C" int me032t8_batch(T_PARAMS);
extern "C" int me032t16_batch(T_PARAMS);
extern "C" int me032t_lanes(){return __builtin_cpu_supports("avx512f")?16:8;}
extern "C" int me032t_batch(T_PARAMS){
    return me032t_lanes()==16?me032t16_batch(T_ARGS):me032t8_batch(T_ARGS);
}
extern "C" int me032ta_batch(T_PARAMS){
    if(count<4 && cap>1 && n>=65536)return prdu_p_batch(PRDU_SPEED,T_ARGS);
    return me032t_batch(T_ARGS);
}
