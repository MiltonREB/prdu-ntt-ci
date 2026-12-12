#include "me032j.h"
#include "me032i.h"
#include "me032k.h"
extern "C" int me032j_backend(unsigned op,size_t n){
    if(!me032i_backend())return 0;
    return op && n>=1024 && __builtin_cpu_supports("avx512ifma")?2:1;
}
extern "C" int me032j_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,JResult* rows,unsigned workers,unsigned* used){
    return me032i_backend()?me032k_batch(op,n,count,a,b,out,rows,workers,used)
                           :me032i_batch(op,n,count,a,b,out,rows,workers,used);
}
