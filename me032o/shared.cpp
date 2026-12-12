#include "me032o.h"
#include "me032p_core.cpp"
#include "region.inc"
#include "slice.inc"
namespace {
#include "team.inc"
thread_local size_t override_block=0;
thread_local bool compact=false;
struct Arena {
    Plan plan;
    size_t span,groups;
    std::vector<uint32_t> a,b;
    Arena(size_t N,size_t g,bool pair):plan(N,1),span(N),groups(g),a(N*g),b(pair?N*g:0){}
    size_t bytes()const{return 4*(2*(span-1)+a.capacity()+b.capacity());}
};
thread_local std::unique_ptr<Arena> arena;
struct Job {
    Arena& mem;
    unsigned op;
    size_t n,N;
    const int64_t *x,*y;
    int64_t* out;
    bool wide;
    template<size_t block,bool sync>
    void row(size_t r,size_t slot,size_t t,size_t nt)const{
        auto a=mem.a.data()+slot*N,b=op?mem.b.data()+slot*N:nullptr;
        const size_t c=2*n-1;
        auto dst=out+r*c;
        auto& plan=mem.plan;
        Team<block,sync> g{plan,t,nt,wide};
        size_t lo=n*t/nt,hi=n*(t+1)/nt;
        encode_block(x+r*n+(op==2?n-hi:lo),hi-lo,a+lo,op==2);
        if(b)encode_block(y+r*n+lo,hi-lo,b+lo,false);
        size_t start=n+(N-n)*t/nt,stop=n+(N-n)*(t+1)/nt;
        std::fill(a+start,a+stop,0);
        if(b)std::fill(b+start,b+stop,0);
        if constexpr(sync){
            #pragma omp barrier
        }
        g.execute(a,b);
        size_t span=b?N:((n+7)&~size_t(7));
        size_t left=g.cut(span,t,8),right=g.cut(span,t+1,8);
        norm(a+left,right-left,plan.inv_n);
        auto center=[](uint32_t v){return int64_t(v)-(v>P/2?int64_t(P):0);};
        for(size_t j=left;j<right;j++){
            if(b){
                size_t dest=j?N-j:0;
                if(dest<c)dst[dest]=center(a[j]);
            }else if(j<n){
                dst[n-1+j]=center(a[j]);
                if(j)dst[n-1-j]=dst[n-1+j];
            }
        }
    }
    template<size_t block> void run(size_t count,unsigned team,unsigned* used)const{
        #pragma omp parallel num_threads(team)
        {
            size_t tid=omp_get_thread_num(),nt=omp_get_num_threads();
            if(!tid)*used=unsigned(nt);
            if(count<nt){
                // All groups handle the same shape, hence identical barrier order.
                size_t slot=tid*count/nt;
                size_t first=(slot*nt+count-1)/count;
                size_t last=((slot+1)*nt+count-1)/count;
                row<block,true>(slot,slot,tid-first,last-first);
            }else{
                for(size_t r=tid;r<count;r+=nt)row<block,false>(r,tid,0,1);
            }
        }
    }
};
}
extern "C" int me032o_compact(int enable){
    if(enable!=0 && enable!=1)return 1;
    compact=enable;return 0;
}
extern "C" int me032o_block(unsigned p){
    if(p && p!=1024 && p!=4096 && p!=16384)return 1;
    override_block=p;return 0;
}
extern "C" size_t me032o_workspace(int release){
    size_t bytes=arena?arena->bytes():0;
    if(release)arena.reset();
    return bytes;
}
extern "C" int me032o_batch(unsigned op,size_t n,size_t count,const int64_t* x,
 const int64_t* y,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    auto fallback=[&](){return me032n_batch(op,n,count,x,y,out,rows,workers,used);};
    if((count>=8 && !compact) || n<65536 || n>4194304 || !count || count>65536 || op>2 ||
       (workers!=2 && workers!=4) || omp_in_parallel() || omp_get_num_procs()<2 || !supports())
        return fallback();
    size_t c=2*n-1;
    Region buffers[]={{uintptr_t(x),8*n*count,8},{uintptr_t(out),8*c*count,8},
        {uintptr_t(rows),sizeof(IResult)*count,alignof(IResult)},
        {uintptr_t(used),sizeof(unsigned),alignof(unsigned)},{uintptr_t(y),8*n*count,8}};
    if((!op && y)||!valid(buffers,op?5:4))return 1;
    size_t N=fft_size(int(n));
    unsigned team=workers==4 && omp_get_num_procs()>=4?4:2;
    size_t groups=std::min(count,size_t(team));
    // One pass for dense, bounded batches. Check rows separately if the
    // conservative batch bound is inconclusive via the established N path.
    size_t nx=0,ny=0;
    int64_t ax=scan(x,n*count,nx),ay=op?scan(y,n*count,ny):ax;
    if((!ax && nx)||(!ay && ny)||ax*ay>int64_t((P-1)/2)/int64_t(n))return fallback();
    try{
        if(!arena || arena->span<N || arena->a.size()<N*groups){
            arena.reset();arena=std::make_unique<Arena>(N,groups,op!=0);
        }
        if(op && arena->b.size()<N*groups)arena->b.resize(N*groups);
    }catch(...){return fallback();}
    arena->plan.n=N;
    arena->plan.inv_n=P-((P-1)>>__builtin_ctzl(N));
    Job job{*arena,op,n,N,x,y,out,bool(me032i_backend())};
    switch(override_block){
        case 1024:job.run<1024>(count,team,used);break;
        case 16384:job.run<16384>(count,team,used);break;
        default:job.run<4096>(count,team,used);
    }
    for(size_t r=0;r<count;r++){rows[r].status=0;rows[r].route=321+op;}
    return 0;
}
