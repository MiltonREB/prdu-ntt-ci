#include "me032g.h"
#include "me032p.h"
#include "me032i.h"
extern "C" int me032i_backend(){
#ifdef FORCE_G
    return 0;
#else
    if(!__builtin_cpu_supports("avx512f"))return 0;
    return 1;
#endif
}
extern "C" int me032i_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    return me032i_backend()?me032p_batch(op,n,count,a,b,out,rows,workers,used)
                           :me032g_batch(op,n,count,a,b,out,rows,workers,used);
}
