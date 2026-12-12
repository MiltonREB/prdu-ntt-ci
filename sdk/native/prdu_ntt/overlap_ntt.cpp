// Independent exact convolution over F_998244353; coefficients < modulus.
#include <algorithm>
#include <cstdint>
#include <vector>
#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C" __attribute__((visibility("default")))
#endif
constexpr uint32_t P=998244353,G=3;
uint32_t mul(uint32_t a,uint32_t b){return uint64_t(a)*b%P;}
uint32_t power(uint32_t a,uint32_t e){uint32_t r=1;while(e){if(e&1)r=mul(r,a);a=mul(a,a);e>>=1;}return r;}
void transform(std::vector<uint32_t>& a,bool inv){
 size_t n=a.size();
 for(size_t i=1,j=0;i<n;i++){size_t b=n>>1;for(;j&b;b>>=1)j^=b;j^=b;if(i<j)std::swap(a[i],a[j]);}
 for(size_t len=2;len<=n;len<<=1){
  uint32_t wlen=power(G,(P-1)/len);if(inv)wlen=power(wlen,P-2);
  for(size_t i=0;i<n;i+=len){uint32_t w=1;for(size_t j=0;j<len/2;j++){
    uint32_t u=a[i+j],v=mul(a[i+j+len/2],w);
    a[i+j]=u+v>=P?u+v-P:u+v;a[i+j+len/2]=u>=v?u-v:u+P-v;w=mul(w,wlen);
  }}
 }
 if(inv){uint32_t q=power(uint32_t(n),P-2);for(auto& x:a)x=mul(x,q);}
}
API int overlap_ntt(const uint8_t* bits,int length,uint32_t* out) noexcept {
 try{
  if(!bits||!out||length<2||length>(1<<22)||length%2)return -1;
  size_t n=1;while(n<size_t(2)*length-1)n<<=1;
  std::vector<uint32_t> a(n),b(n);int ones=0;
  for(int i=0;i<length;i++){if(bits[i]>1)return -2;ones+=bits[i];a[i]=bits[i];b[length-1-i]=1-bits[i];}
  if(ones!=length/2)return -3;
  transform(a,false);transform(b,false);for(size_t i=0;i<n;i++)a[i]=mul(a[i],b[i]);transform(a,true);
  uint64_t sum=0;for(int i=0;i<2*length-1;i++){if(a[i]>uint32_t(ones))return -4;sum+=a[i];out[i]=a[i];}
  if(a[length-1]!=0||sum!=uint64_t(ones)*ones)return -5;
  return 0;
 }catch(...){return -6;}
}
