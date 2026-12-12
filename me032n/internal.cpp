#include "me032n.h"
#include "me032p_core.cpp"
#include "region.inc"
#include "slice.inc"
namespace {
constexpr size_t chunk=4096;
struct Team {
    const Plan& plan;
    size_t tid,threads;
    bool wide;
    size_t cut(size_t n,size_t slot,size_t align=1) const {
        return n/align*slot/threads*align;
    }
    template<bool F> void part(uint32_t* a,size_t h,bool four,size_t lo,size_t hi) const {
        auto r=plan.roots.get(),q=plan.quot.get();
        if(wide){h512::slice<F>(lo,hi,a,0,h,four,r,q);return;}
        if(four)(F?dif_fused:fused)(a,h,r+h-1,q+h-1,r+2*h-1,q+2*h-1,lo,hi);
        else (F?dif_last:last)(a,h,r+h-1,q+h-1,lo,hi);
    }
    // Each task owns the same interval on all two or four butterfly legs.
    template<bool F> void stage(uint32_t* a,uint32_t* b,size_t h,bool four) const {
        size_t width=h*(four?4:2),tile=std::min(h,size_t(2048));
        size_t per=h/tile,tasks=plan.n/width*per;
        for(size_t k=cut(tasks,tid);k<cut(tasks,tid+1);k++){
            size_t offset=k/per*width,lo=k%per*tile;
            part<F>(a+offset,h,four,lo,lo+tile);
            if(b)part<F>(b+offset,h,four,lo,lo+tile);
        }
        #pragma omp barrier
    }
    template<bool F> void base(uint32_t* a) const {
        auto w=plan.roots.get(),q=plan.quot.get();
        if(wide)h512::block16<F>(a,chunk,w,q);
        else if constexpr(F){
            small_range<true>(a,0,chunk,4,true,w+3,q+3,w+7,q+7);
            small_range<true>(a,0,chunk,1,true,w,q,w+1,q+1);
        }else{
            small_range<false>(a,0,chunk,1,true,w,q,w+1,q+1);
            small_range<false>(a,0,chunk,4,true,w+3,q+3,w+7,q+7);
        }
    }
    // All remaining stages are independent within each contiguous block.
    template<bool F> void local(uint32_t* a) const {
        if constexpr(!F)base<false>(a);
        for(size_t j=16;j<chunk;j*=4){
            size_t h=F?chunk*4/j:j;
            if(wide)h512::stage<F>(a,chunk,h,true,plan.roots.get(),plan.quot.get());
            else for(size_t k=0;k<chunk;k+=4*h)part<F>(a+k,h,true,0,h);
        }
        if constexpr(F)base<true>(a);
    }
    void execute(uint32_t* a,uint32_t* b) const {
        const size_t N=plan.n;
        size_t len=N;
        if(__builtin_ctzl(N)&1){stage<true>(a,b,N/2,false);len/=2;}
        for(size_t l=len;l>chunk;l/=4)stage<true>(a,b,l/4,true);
        const size_t first=cut(N,tid,chunk),end=cut(N,tid+1,chunk);
        for(size_t k=first;k<end;k+=chunk){
            local<true>(a+k);
            if(b){
                local<true>(b+k);
                products8(a+k,b+k,a+k,chunk);
                local<false>(a+k);
            }
        }
        if(!b){
            #pragma omp barrier
            if(!tid){
                a[0]=mul(a[0],a[0]);a[1]=mul(a[1],a[1]);
                for(size_t h=2;h<16;h*=2)for(size_t j=0;j<h/2;j++)
                    a[h+j]=a[2*h-1-j]=mul(a[h+j],a[2*h-1-j]);
            }
            for(size_t h=16;h<N;h*=2)
                for(size_t j=cut(h/2,tid,8);j<cut(h/2,tid+1,8);j+=8)spectral8(a,h,j);
            #pragma omp barrier
            for(size_t k=first;k<end;k+=chunk)local<false>(a+k);
        }
        #pragma omp barrier
        for(size_t h=chunk;h<len;h*=4)stage<false>(a,nullptr,h,true);
        if(len<N)stage<false>(a,nullptr,N/2,false);
    }
};
}
extern "C" size_t me032n_workspace(int release){return m_p_workspace(release);}
extern "C" int me032n_batch(unsigned op,size_t n,size_t count,const int64_t* x,
 const int64_t* y,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    if(n<65536 || n>4194304 || count!=1 || op>2 || (workers!=2 && workers!=4) ||
       omp_in_parallel() || omp_get_num_procs()<2 || !supports())
        return me032m_batch(op,n,count,x,y,out,rows,workers,used);
    size_t c=2*n-1;
    Region buffers[]={{uintptr_t(x),8*n,8},{uintptr_t(out),8*c,8},
        {uintptr_t(rows),sizeof(IResult),alignof(IResult)},
        {uintptr_t(used),sizeof(unsigned),alignof(unsigned)},{uintptr_t(y),8*n,8}};
    if((!op && y)||!valid(buffers,op?5:4))return 1;
    size_t nx=0,ny=0;
    int64_t ax=scan(x,n,nx),ay=op?scan(y,n,ny):ax;
    if((!ax && nx)||(!ay && ny)||ax*ay>int64_t((P-1)/2)/int64_t(n))
        return me032m_batch(op,n,count,x,y,out,rows,workers,used);
    size_t N=fft_size(int(n));
    Cache* storage;
    try{
        storage=&acquire(N);
        if(op && storage->b.size()<N)storage->b.resize(N);
    }catch(...){return me032m_batch(op,n,count,x,y,out,rows,workers,used);}
    auto& plan=storage->plan;
    auto a=storage->a.data(),b=op?storage->b.data():nullptr;
    bool wide=me032i_backend();
    int team=workers==4 && omp_get_num_procs()>=4?4:2;
    #pragma omp parallel num_threads(team)
    {
        size_t t=omp_get_thread_num(),nt=omp_get_num_threads();
        if(!t)*used=unsigned(nt);
        Team g{plan,t,nt,wide};
        size_t lo=n*t/nt,hi=n*(t+1)/nt;
        encode_block(x+(op==2?n-hi:lo),hi-lo,a+lo,op==2);
        if(b)encode_block(y+lo,hi-lo,b+lo,false);
        size_t start=n+(N-n)*t/nt,stop=n+(N-n)*(t+1)/nt;
        std::fill(a+start,a+stop,0);
        if(b)std::fill(b+start,b+stop,0);
        #pragma omp barrier
        g.execute(a,b);
        size_t span=b?N:((n+7)&~size_t(7));
        size_t left=g.cut(span,t,8),right=g.cut(span,t+1,8);
        norm(a+left,right-left,plan.inv_n);
        auto center=[](uint32_t v){return int64_t(v)-(v>P/2?int64_t(P):0);};
        for(size_t j=left;j<right;j++){
            if(b){
                size_t dest=j?N-j:0;
                if(dest<c)out[dest]=center(a[j]);
            }else if(j<n){
                out[n-1+j]=center(a[j]);
                if(j)out[n-1-j]=out[n-1+j];
            }
        }
    }
    rows->status=0;rows->route=321+op;return 0;
}
