#include "me032w.h"
#include "me032v.h"
// hints: 0 general, 1 repeated y, 2 CPU priority, 3 discard WF cache
extern "C" int me032x_batch(unsigned op,size_t n,size_t rows,const int64_t* x,const int64_t* y,int64_t* out,GResult* state,unsigned cap,unsigned* used,unsigned hint){
    if(hint>3)return 1;
    if(hint==3)me032w_clear();
    auto f=me032v_batch;
    if(hint==2)f=me032w_batch;
    if(hint==1 && rows==1 && (op==1 || op==2) && n>=65536 && n<=4194304 &&
       (cap==1 || cap==2 || cap==4))f=me032wf_batch;
    return f(op,n,rows,x,y,out,state,cap,used);
}
extern "C" int me032x_hit(){return me032w_hit();}
