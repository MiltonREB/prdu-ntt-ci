#include "me032g.h"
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
extern "C" int me032g_batch(unsigned op,size_t n,size_t count,const int64_t* a,
                 const int64_t* b,int64_t* out,GResult* rows,
                 unsigned workers,unsigned* used){
    if(op>2 || !n || n>65536 || !count || count>65536 || !workers || (workers!=1&&workers!=2&&workers!=4) ||
       (op==0 && b))return 1;
    const size_t width=2*n-1;
    Region buffers[]={{uintptr_t(a),8*n*count,8},{uintptr_t(out),8*width*count,8},
        {uintptr_t(rows),sizeof(GResult)*count,alignof(GResult)},
        {uintptr_t(used),sizeof(unsigned),alignof(unsigned)},{uintptr_t(b),8*n*count,8}};
    if(!valid(buffers,op?5:4))return 1;
    auto one=[&](size_t i){
        auto& row=rows[i];row.route=0;
        row.status=op==0?me032_auto(a+i*n,n,out+i*width,width,1,1,&row.route)
          :(op==1?me032_poly:me032_cross)(a+i*n,n,b+i*n,n,out+i*width,width,1,1,&row.route);
        return int(row.status!=0);
    };
    int failed=0;
    unsigned team=1;
    if(workers>=2 && count>=4 && count*n>=2048 && !omp_in_parallel()){
        int available=omp_get_num_procs();
        if(available>=2)team=2;
        if(workers==4 && available>=4 && count>=8 && count*n>=16384)team=4;
    }
    if(team>1){
        #pragma omp parallel num_threads(team) reduction(|:failed)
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
