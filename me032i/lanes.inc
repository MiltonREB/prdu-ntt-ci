#if AVX
namespace h512 {
#define LANE __attribute__((target("avx512f,avx2")))
template<int H,bool Forward>
LANE static inline Z butterfly(Z a,Z w,Z q){
    const Z idx=_mm512_xor_si512(_mm512_setr_epi32(0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15),_mm512_set1_epi32(H));
    constexpr __mmask16 upper=H==1?0xaaaa:H==2?0xcccc:H==4?0xf0f0:0xff00;
    if constexpr(!Forward && H>1)a=_mm512_mask_blend_epi32(upper,a,times(a,w,q));
    Z peer=_mm512_permutexvar_epi32(idx,a);
    Z sum=reduce(plus(a,peer));
    Z diff=minus(plus(peer,_mm512_set1_epi32(P)),a);
    if constexpr(Forward && H>1)diff=times(diff,w,q);else diff=reduce(diff);
    return _mm512_mask_blend_epi32(upper,sum,diff);
}
template<bool Forward> LANE static void block16(uint32_t* a,size_t n,const uint32_t* w,const uint32_t* q){
    const Z idx=_mm512_setr_epi32(0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15);
    Z w2=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(1)),read(w+1));
    Z q2=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(1)),read(q+1));
    Z w4=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(3)),read(w+3));
    Z q4=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(3)),read(q+3));
    Z w8=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(7)),read(w+7));
    Z q8=_mm512_permutexvar_epi32(_mm512_and_si512(idx,_mm512_set1_epi32(7)),read(q+7));
    for(size_t i=0;i<n;i+=16){
        Z v=read(a+i);
        if constexpr(Forward){
            v=butterfly<8,true>(v,w8,q8);v=butterfly<4,true>(v,w4,q4);
            v=butterfly<2,true>(v,w2,q2);v=butterfly<1,true>(v,w2,q2);
        }else{
            v=butterfly<1,false>(v,w2,q2);v=butterfly<2,false>(v,w2,q2);
            v=butterfly<4,false>(v,w4,q4);v=butterfly<8,false>(v,w8,q8);
        }
        put(a+i,v);
    }
}
#undef LANE
// floor(((t >> 29) * MU) / 2^32) via IFMA high 52 bits.
// Both factors fit 52 bits including the 20-bit shift of MU.
__attribute__((target("avx512f,avx512ifma")))
static void products_ifma(uint32_t* a,const uint32_t* b,size_t n){
    const Z mu=_mm512_set1_epi64(uint64_t(MU)<<20);
    const Z p=_mm512_set1_epi64(P);
    for(size_t i=0;i<n;i+=16){
        Z x=read(a+i),y=read(b+i);
        Z u=_mm512_mul_epu32(x,y),v=_mm512_mul_epu32(_mm512_srli_epi64(x,32),_mm512_srli_epi64(y,32));
        Z qu=_mm512_madd52hi_epu64(_mm512_setzero_si512(),_mm512_srli_epi64(u,29),mu);
        Z qv=_mm512_madd52hi_epu64(_mm512_setzero_si512(),_mm512_srli_epi64(v,29),mu);
        u=_mm512_sub_epi64(u,_mm512_mul_epu32(qu,p));v=_mm512_sub_epi64(v,_mm512_mul_epu32(qv,p));
        put(a+i,reduce(_mm512_mask_blend_epi32(0xaaaa,u,_mm512_slli_epi64(v,32))));
    }
}
}
#endif
