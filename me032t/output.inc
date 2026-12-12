// Normalize directly into signed output. Do not materialize normalized scratch.
static VEC __m256i centered8(__m256i x,__m256i w,__m256i q){
    auto z=mulv(x,w,q);
    auto mask=_mm256_cmpgt_epi32(z,_mm256_set1_epi32((P-1)/2));
    return _mm256_sub_epi32(z,_mm256_and_si256(mask,_mm256_set1_epi32(P)));
}
static VEC void write8(int64_t* dst,__m256i z){
    _mm256_storeu_si256((__m256i*)dst,_mm256_cvtepi32_epi64(_mm256_castsi256_si128(z)));
    _mm256_storeu_si256((__m256i*)(dst+4),_mm256_cvtepi32_epi64(_mm256_extracti128_si256(z,1)));
}
static int64_t scalar_center(uint32_t v,uint32_t inv){
    uint32_t z=mul(v,inv);
    return int64_t(z)-(z>(P-1)/2?int64_t(P):0);
}
static VEC void decode_pair(uint32_t* a,size_t N,size_t c,int64_t* out,uint32_t inv){
    auto w=_mm256_set1_epi32(inv),q=_mm256_set1_epi32(uint32_t((uint64_t(inv)<<32)/P));
    out[0]=scalar_center(a[0],inv);
    size_t j=1;
    for(;j+8<=c;j+=8)
        write8(out+j,reverse8(centered8(ld(a+N-j-7),w,q)));
    for(;j<c;j++)out[j]=scalar_center(a[N-j],inv);
}
static VEC void decode_auto(uint32_t* a,size_t n,int64_t* y,uint32_t inv){
    auto w=_mm256_set1_epi32(inv),q=_mm256_set1_epi32(uint32_t((uint64_t(inv)<<32)/P));
    auto mid=y+n-1;
    mid[0]=scalar_center(a[0],inv);
    size_t j=1;
    for(;j+8<=n;j+=8){
        auto z=centered8(ld(a+j),w,q);
        write8(mid+j,z);
        write8(mid-j-7,reverse8(z));
    }
    for(;j<n;j++)mid[j]=*(mid-j)=scalar_center(a[j],inv);
}
