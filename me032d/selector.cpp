#include "me032.h"
extern "C" {
decltype(me032_auto) b_auto,c_auto;
decltype(me032_poly) b_poly,c_poly,b_cross,c_cross;
decltype(me032_release) b_release,c_release;
size_t c_cache_bytes() noexcept;
}
namespace {
struct History {
    unsigned extent=0, streak=0, b_extent=0, last=0;
};
thread_local History state;
using Fn=decltype(&me032_poly);
int route_pair(Fn b,Fn c,const int64_t* x,size_t n,const int64_t* y,size_t m,
               int64_t* out,size_t count,uint32_t policy,uint32_t opt,uint32_t* route) noexcept {
    state.last=0;
    if(n<256 || n>4096 || m<256 || m>4096 || policy!=1 || opt!=1)
        return b(x,n,y,m,out,count,policy,opt,route);
    // ceil_pow2(n+m-1), bounded by 8192.
    unsigned N=1u<<(32-__builtin_clz(unsigned(n+m-2)));
    bool repeat=N==state.extent;
    unsigned streak=repeat ? (state.streak<4?state.streak+1:4) : 1;
    // First extent stays on B. After a change switch back on the fourth call.
    if(!state.extent)streak=4;
    bool fixed=streak==4;
    int rc=(fixed?b:c)(x,n,y,m,out,count,policy,opt,route);
    if(!rc && (*route==322 || *route==323)){
        state.extent=N;state.streak=streak;
        state.last=fixed?1:2;
        if(fixed)state.b_extent=N;
    }
    return rc;
}
}
extern "C" unsigned me032_last_engine() noexcept {return state.last;}
extern "C" size_t me032_cache_bytes() noexcept {
    // B retains roots + Shoup quotients and both vectors at its current extent.
    return c_cache_bytes()+(state.b_extent?16*state.b_extent-8:0);
}
extern "C" void me032_release() noexcept {b_release();c_release();state={};}
extern "C" int me032_auto(const int64_t* x,size_t n,int64_t* o,size_t k,uint32_t p,uint32_t t,uint32_t* r) noexcept {
    int rc=c_auto(x,n,o,k,p,t,r);
    state.last=(!rc && *r==321)?2:0;
    return rc;
}
extern "C" int me032_poly(const int64_t* x,size_t n,const int64_t* y,size_t m,int64_t* o,size_t k,uint32_t p,uint32_t t,uint32_t* r) noexcept {
    return route_pair(b_poly,c_poly,x,n,y,m,o,k,p,t,r);
}
extern "C" int me032_cross(const int64_t* x,size_t n,const int64_t* y,size_t m,int64_t* o,size_t k,uint32_t p,uint32_t t,uint32_t* r) noexcept {
    return route_pair(b_cross,c_cross,x,n,y,m,o,k,p,t,r);
}
