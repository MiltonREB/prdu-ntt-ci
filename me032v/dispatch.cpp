#include "me032v.h"
#include "me032p_policy.h"
#define ARGS unsigned op,size_t n,size_t rows,const int64_t* x,const int64_t* y,int64_t* out,GResult* state,unsigned cap,unsigned* used
#define VALUES op,n,rows,x,y,out,state,cap,used
extern "C" int me032v_batch(ARGS){return prdu_p_batch(PRDU_SPEED,VALUES);}
extern "C" int me032va_batch(ARGS){
    if(rows>=4 && n>=65536 && n<=131072)return me032t_batch(VALUES);
    return me032v_batch(VALUES);
}
