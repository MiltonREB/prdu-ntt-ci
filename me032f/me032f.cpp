#include "me032f.h"
#include "me032.h"
#include <omp.h>
namespace {
struct Region {uintptr_t base;size_t bytes;size_t align;};
bool valid(const Region* v,int length){
    for(int i=0;i<length;i++){
        auto x=v[i];
        if(!x.base || x.base%x.align || x.base>UINTPTR_MAX-x.bytes)return false;
        for(int j=0;j<i;j++)
            if(x.base<v[j].base+v[j].bytes && v[j].base<x.base+x.bytes)return false;
    }
    return true;
}
}
extern "C" int me032f_batch(unsigned op,size_t n,size_t count,const int64_t* a,
                 const int64_t* b,int64_t* out,FResult* rows,
                 unsigned workers,unsigned* used){
    if(op>2 || !n || n>4096 || !count || count>65536 || !workers || workers>2 ||
       (op==0 && b))return 1;
    const size_t width=2*n-1;
    Region buffers[]={{uintptr_t(a),8*n*count,8},{uintptr_t(out),8*width*count,8},
        {uintptr_t(rows),sizeof(FResult)*count,alignof(FResult)},
        {uintptr_t(used),sizeof(unsigned),alignof(unsigned)},{uintptr_t(b),8*n*count,8}};
    if(!valid(buffers,op?5:4))return 1;
    auto one=[&](size_t i){
        auto& row=rows[i];row.route=0;
        row.status=op==0?me032_auto(a+i*n,n,out+i*width,width,1,1,&row.route)
          :(op==1?me032_poly:me032_cross)(a+i*n,n,b+i*n,n,out+i*width,width,1,1,&row.route);
        return int(row.status!=0);
    };
    int failed=0;
    if(workers==2 && count>=4 && count*n>=2048 && omp_get_num_procs()>=2 && !omp_in_parallel()){
        #pragma omp parallel num_threads(2) reduction(|:failed)
        {
            #pragma omp master
            *used=omp_get_num_threads();
            #pragma omp for schedule(static)
            for(size_t i=0;i<count;i++)failed|=one(i);
        }
    }else{
        *used=1;
        for(size_t i=0;i<count;i++)failed|=one(i);
    }
    return failed?2:0;
}
