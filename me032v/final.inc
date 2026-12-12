// DIT output index i maps to -i for the linear product. Only [0,n) is
// needed for autocorrelation. Keep the final butterfly in registers.
template<bool pair> static VEC inline void emit8(__m256i v,size_t i,size_t N,size_t n,int64_t* dst){
    if constexpr(pair){
        if(i && N-i<2*n-1){
            write8(dst+(N-i-7),reverse8(v));
            return;
        }
        if(i && N-i-7>=2*n-1)return;
    }else{
        if(i>=n)return;
        if(i+8<=n){
            write8(dst+(n-1+i),v);
            write8(dst+(n-1-i-7),reverse8(v));
            return;
        }
    }
    alignas(32) int32_t lane[8];
    _mm256_store_si256((__m256i*)lane,v);
    for(size_t k=0;k<8;k++){
        size_t j=i+k;
        if constexpr(pair){
            size_t pos=j?N-j:0;
            if(pos<2*n-1)dst[pos]=lane[k];
        }else if(j<n)dst[n-1+j]=dst[n-1-j]=lane[k];
    }
}
template<bool pair> static VEC inline void send8(__m256i v,size_t i,size_t N,size_t n,int64_t* dst){
    auto neg=_mm256_cmpgt_epi32(v,_mm256_set1_epi32((P-1)/2));
    emit8<pair>(_mm256_sub_epi32(v,_mm256_and_si256(neg,_mm256_set1_epi32(P))),i,N,n,dst);
}
template<bool pair> __attribute__((target("avx512f,avx2")))
static inline void send16(__m512i v,size_t i,size_t N,size_t n,int64_t* dst){
    send8<pair>(_mm512_castsi512_si256(v),i,N,n,dst);
    send8<pair>(_mm512_extracti64x4_epi64(v,1),i+8,N,n,dst);
}
