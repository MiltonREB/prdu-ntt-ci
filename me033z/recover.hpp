#pragma once
#include <immintrin.h>
#include <cstdint>
namespace z10 {
constexpr uint32_t prime=998244353;
// Table entries encode nonzero roots. q = floor(w*2^32/p), w = high(q*p)+1.
inline uint32_t root(uint32_t q){return uint32_t((uint64_t(q)*prime)>>32)+1;}
inline __m256i roots(__m256i q){
 const auto p=_mm256_set1_epi32(prime);
 auto even=_mm256_srli_epi64(_mm256_mul_epu32(q,p),32);
 auto odd=_mm256_mul_epu32(_mm256_srli_epi64(q,32),p);
 return _mm256_add_epi32(_mm256_blend_epi32(even,odd,0xaa),_mm256_set1_epi32(1));
}
}
