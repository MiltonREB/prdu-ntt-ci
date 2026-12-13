#include "recover.hpp"
#include <cstdio>
int main(){
 using namespace z10;
 alignas(32) uint32_t q[8],v[8];
 for(uint32_t i=1;i<prime;i+=8){
  for(int j=0;j<8;j++)q[j]=(uint64_t(i+j)<<32)/prime;
  _mm256_store_si256((__m256i*)v,roots(_mm256_load_si256((__m256i*)q)));
  for(int j=0;j<8;j++)if(v[j]!=i+j)return 1;
 }
 printf("%u nonzero elements OK\n",prime-1);
}
