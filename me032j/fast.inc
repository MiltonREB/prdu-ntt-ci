// AVX512F path only. Keep peak unsigned so abs(INT64_MIN) fails the bound.
#define J512 __attribute__((target("avx512f,avx2")))
J512 static int64_t scan(const int64_t* x,size_t n,size_t& count){
    __m512i top=_mm512_setzero_si512();
    count=0;
    for(size_t i=0;i<n;i+=8){
        __mmask8 mask=(n-i>=8)?255:(1u<<(n-i))-1;
        auto v=_mm512_abs_epi64(_mm512_maskz_loadu_epi64(mask,x+i));
        top=_mm512_max_epu64(top,v);
        count+=__builtin_popcount(_mm512_cmpneq_epi64_mask(v,_mm512_setzero_si512()));
    }
    auto peak=_mm512_reduce_max_epu64(top);
    return peak>(P-1)/2?0:int64_t(peak);
}
// All inputs have passed scan. Low 32 bits preserve the signed value.
J512 static void encode_block(const int64_t* x,size_t n,uint32_t* dest,bool reverse){
    size_t i=0;
    const auto order=_mm512_setr_epi32(15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0);
    for(;i+16<=n;i+=16){
        auto p=x+(reverse?n-i-16:i);
        auto v=_mm512_inserti64x4(_mm512_castsi256_si512(_mm512_cvtepi64_epi32(_mm512_loadu_si512(p))),
                                  _mm512_cvtepi64_epi32(_mm512_loadu_si512(p+8)),1);
        v=_mm512_mask_add_epi32(v,_mm512_cmplt_epi32_mask(v,_mm512_setzero_si512()),v,_mm512_set1_epi32(P));
        h512::put(dest+i,reverse?_mm512_permutexvar_epi32(order,v):v);
    }
    for(;i<n;i++){
        int64_t v=x[reverse?n-1-i:i];
        dest[i]=uint32_t(v<0?v+P:v);
    }
}
// Inverse by positive roots. Output j reads transform position (-j) mod N.
J512 static void decode_pair(uint32_t* a,size_t N,size_t c,int64_t* out,uint32_t inv){
    auto centered=[inv](uint32_t x){auto v=mul(x,inv);return int64_t(v)-(v>P/2?int64_t(P):0);};
    out[0]=centered(a[0]);
    auto w=_mm512_set1_epi32(inv),q=_mm512_set1_epi32(uint32_t((uint64_t(inv)<<32)/P));
    auto rev=_mm512_setr_epi32(15,14,13,12,11,10,9,8,7,6,5,4,3,2,1,0);
    size_t j=1;
    for(;j+16<=c;j+=16){
        auto v=h512::times(h512::read(a+N-j-15),w,q);
        v=_mm512_mask_sub_epi32(v,_mm512_cmpgt_epi32_mask(v,_mm512_set1_epi32(P/2)),v,_mm512_set1_epi32(P));
        v=_mm512_permutexvar_epi32(rev,v);
        _mm512_storeu_si512(out+j,_mm512_cvtepi32_epi64(_mm512_castsi512_si256(v)));
        _mm512_storeu_si512(out+j+8,_mm512_cvtepi32_epi64(_mm512_extracti64x4_epi64(v,1)));
    }
    for(;j<c;j++)out[j]=centered(a[N-j]);
}
#undef J512
