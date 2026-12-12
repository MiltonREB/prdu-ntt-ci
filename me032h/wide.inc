// Single-worker stages; no nested OpenMP regions. Canonical inputs and outputs.
#if AVX
#define WIDE __attribute__((target("avx512f,avx2")))
namespace h512 {
using Z=__m512i;
WIDE static inline Z read(const uint32_t* p){return _mm512_loadu_si512(p);}
WIDE static inline void put(uint32_t* p,Z x){_mm512_storeu_si512(p,x);}
WIDE static inline Z plus(Z x,Z y){return _mm512_add_epi32(x,y);}
WIDE static inline Z minus(Z x,Z y){return _mm512_sub_epi32(x,y);}
WIDE static inline Z reduce(Z x){return _mm512_min_epu32(x,minus(x,_mm512_set1_epi32(P)));}
WIDE static inline Z reduce4(Z x){return reduce(_mm512_min_epu32(x,minus(x,_mm512_set1_epi32(2*P))));}
// For x < 4P < 2^32 and w < P, Shoup residual is in [0,2P).
WIDE static inline Z times(Z x,Z w,Z q){
    Z even=_mm512_srli_epi64(_mm512_mul_epu32(x,q),32);
    Z odd=_mm512_mul_epu32(_mm512_srli_epi64(x,32),_mm512_srli_epi64(q,32));
    Z hi=_mm512_mask_blend_epi32(0xaaaa,even,odd);
    return reduce(minus(_mm512_mullo_epi32(x,w),_mm512_mullo_epi32(hi,_mm512_set1_epi32(P))));
}
template<bool F> WIDE static void stage(uint32_t* a,size_t n,size_t h,bool four,const uint32_t* roots,const uint32_t* quot){
    const auto w=roots+h-1,q=quot+h-1;
    const auto p=_mm512_set1_epi32(P),p2=_mm512_set1_epi32(2*P);
    if(h<8){small_range<F>(a,0,n,h,four,w,q,four?w+h:nullptr,four?q+h:nullptr);return;}
    for(size_t i=0;i<n;i+=(four?4:2)*h){
        if(h==8){
            if(four){if(F) dif_fused(a+i,h,w,q,w+h,q+h,0,h);else fused(a+i,h,w,q,w+h,q+h,0,h);}
            else{if(F) dif_last(a+i,h,w,q,0,h);else last(a+i,h,w,q,0,h);}
            continue;
        }
        for(size_t j=0;j<h;j+=16){
            auto b=a+i+j;
            Z x=read(b),y=read(b+h),r=read(w+j),s=read(q+j);
            if(!four){
                if constexpr(F){put(b,reduce(plus(x,y)));put(b+h,times(minus(plus(x,p),y),r,s));}
                else{y=times(y,r,s);put(b,reduce(plus(x,y)));put(b+h,reduce(minus(plus(x,p),y)));}
                continue;
            }
            Z z=read(b+2*h),t=read(b+3*h);
            Z r0=read(w+h+j),s0=read(q+h+j),r1=read(w+2*h+j),s1=read(q+2*h+j);
            if constexpr(F){
                Z u=plus(x,z),v=plus(y,t);
                Z l=times(minus(plus(x,p),z),r0,s0),m=times(minus(plus(y,p),t),r1,s1);
                put(b,reduce4(plus(u,v)));put(b+h,times(minus(plus(u,p2),v),r,s));
                put(b+2*h,reduce(plus(l,m)));put(b+3*h,times(minus(plus(l,p),m),r,s));
            }else{
                y=times(y,r,s);t=times(t,r,s);
                Z u=plus(x,y),v=minus(plus(x,p),y);
                Z l=times(plus(z,t),r0,s0),m=times(minus(plus(z,p),t),r1,s1);
                put(b,reduce4(plus(u,l)));put(b+2*h,reduce4(minus(plus(u,p),l)));
                put(b+h,reduce4(plus(v,m)));put(b+3*h,reduce4(minus(plus(v,p),m)));
            }
        }
    }
}
}
#undef WIDE
#endif
