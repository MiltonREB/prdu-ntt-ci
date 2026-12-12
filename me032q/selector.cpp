#include "me032q.h"
#include "me032j.h"

extern "C" int me032q_route(unsigned mode,unsigned op,size_t n,size_t count,unsigned cap){
    if(mode>Q_SERIAL || op>2 || !n || n>4194304 || !count || count>65536 ||
       (cap!=1 && cap!=2 && cap!=4)) return -1;
    if(mode==Q_SERIAL || cap==1) return Q_P1;
    if(count==1 && n>=524288) return Q_O;
    // J splits rows in pairs of workers for medium batches.
    if(count>=4 && (n<=65536 || (mode==Q_EFFICIENT && count<8))) return Q_J;
    if(mode==Q_EFFICIENT && count==1 && n<=65536 && op==0) return Q_P1;
    return Q_P0;
}

extern "C" int me032q_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned cap,unsigned* used){
    int route=me032q_route(mode,op,n,count,cap);
    if(route<0) return 1;
    if(route==Q_J) return me032j_batch(op,n,count,a,b,out,rows,cap,used);
    if(route==Q_O) return me032o_batch(op,n,count,a,b,out,rows,cap,used);
    return prdu_p_batch(route==Q_P1?PRDU_MEMORY:PRDU_SPEED,op,n,count,a,b,out,rows,cap,used);
}
