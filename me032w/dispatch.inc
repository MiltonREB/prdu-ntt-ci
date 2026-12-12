#include "me032w.h"
#include "me032u.h"
#include "me032v.h"
#define ARGS unsigned op,size_t n,size_t rows,const int64_t* x,const int64_t* y,int64_t* out,GResult* state,unsigned cap,unsigned* used
#define VALUES op,n,rows,x,y,out,state,cap,used
extern "C" int me032w_hit(){return last_hit;}
extern "C" void me032w_clear(){arena.reset();last_hit=false;}
extern "C" int me032w_batch(ARGS){
    last_hit=false;
    if(rows>=4 && n>=65536 && n<=131072)return me032t_batch(VALUES);
    if(n==131072 && rows<=3)return me032u_batch(VALUES);
    return me032v_batch(VALUES);
}
static int fixed_call(bool reuse,ARGS){
    last_hit=false;
    if(rows!=1 || (op!=1 && op!=2) || n<65536 || n>4194304 ||
       (cap!=1 && cap!=2 && cap!=4))return 1;
    enable_reuse=reuse;
    int rc=prdu_shared_call(4096,VALUES);
    enable_reuse=false;
    return rc;
}
extern "C" int me032wf_batch(ARGS){return fixed_call(true,VALUES);}
extern "C" int me032w0_batch(ARGS){return fixed_call(false,VALUES);}
