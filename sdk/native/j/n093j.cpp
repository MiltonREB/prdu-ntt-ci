// N08.9 small-stage AVX2 on N08.7: forward DIF, spectral pairing in bit-reversed order, DIT return. Derived from N05.
#define overlap_ntt frozen_overlap_ntt
#include "../prdu_ntt/overlap_ntt.cpp"
#undef overlap_ntt
#include <omp.h>
#include <memory>
#include <algorithm>
#if !defined(PRDU_N093_FORCE_SCALAR) && (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#define AVX 1
#define VEC __attribute__((target("avx2")))
#else
#define AVX 0
#endif
static bool supports(){
#if AVX
return __builtin_cpu_supports("avx2");
#else
return false;
#endif
}
API int n093_simd_available() noexcept{return supports();}
#if AVX
static VEC __m256i red(__m256i x){return _mm256_min_epu32(x,_mm256_sub_epi32(x,_mm256_set1_epi32(P)));}
static VEC __m256i addv(__m256i x,__m256i y){return red(_mm256_add_epi32(x,y));}
static VEC __m256i subv(__m256i x,__m256i y){return red(_mm256_sub_epi32(_mm256_add_epi32(x,_mm256_set1_epi32(P)),y));}
// Shoup quotient q=floor(w*2^32/P). Residue before correction is <2P<2^31.
static VEC __m256i mulv(__m256i x,__m256i w,__m256i q){
 auto even=_mm256_srli_epi64(_mm256_mul_epu32(x,q),32);
 auto odd=_mm256_mul_epu32(_mm256_srli_epi64(x,32),_mm256_srli_epi64(q,32));
 auto quo=_mm256_blend_epi32(even,odd,0xaa);
 return red(_mm256_sub_epi32(_mm256_mullo_epi32(x,w),_mm256_mullo_epi32(quo,_mm256_set1_epi32(P))));
}
static VEC __m256i ld(const uint32_t* p){return _mm256_loadu_si256(reinterpret_cast<const __m256i*>(p));}
static VEC void st(uint32_t* p,__m256i x){_mm256_storeu_si256(reinterpret_cast<__m256i*>(p),x);}
static VEC void fused(uint32_t* a,size_t h,const uint32_t* w,const uint32_t* wq,const uint32_t* z,const uint32_t* zq,size_t begin,size_t end){
 for(size_t j=begin;j<end;j+=8){auto a0=ld(a+j),a1=mulv(ld(a+j+h),ld(w+j),ld(wq+j));auto a2=ld(a+j+2*h),a3=mulv(ld(a+j+3*h),ld(w+j),ld(wq+j));
 auto u=addv(a0,a1),v=subv(a0,a1);auto x=mulv(addv(a2,a3),ld(z+j),ld(zq+j)),y=mulv(subv(a2,a3),ld(z+j+h),ld(zq+j+h));
 st(a+j,addv(u,x));st(a+j+2*h,subv(u,x));st(a+j+h,addv(v,y));st(a+j+3*h,subv(v,y));}
}
static VEC void last(uint32_t* a,size_t h,const uint32_t* w,const uint32_t* q,size_t begin,size_t end){for(size_t j=begin;j<end;j+=8){auto u=ld(a+j),v=mulv(ld(a+j+h),ld(w+j),ld(q+j));st(a+j,addv(u,v));st(a+j+h,subv(u,v));}}
static VEC void dif_fused(uint32_t* a,size_t h,const uint32_t* w,const uint32_t* wq,const uint32_t* z,const uint32_t* zq,size_t begin,size_t end){
 for(size_t j=begin;j<end;j+=8){auto a0=ld(a+j),a1=ld(a+j+h),a2=ld(a+j+2*h),a3=ld(a+j+3*h);
 auto x=addv(a0,a2),y=addv(a1,a3),u=mulv(subv(a0,a2),ld(z+j),ld(zq+j)),v=mulv(subv(a1,a3),ld(z+j+h),ld(zq+j+h));
 st(a+j,addv(x,y));st(a+j+h,mulv(subv(x,y),ld(w+j),ld(wq+j)));st(a+j+2*h,addv(u,v));st(a+j+3*h,mulv(subv(u,v),ld(w+j),ld(wq+j)));}
}
static VEC void dif_last(uint32_t* a,size_t h,const uint32_t* w,const uint32_t* q,size_t begin,size_t end){for(size_t j=begin;j<end;j+=8){auto u=ld(a+j),v=ld(a+j+h);st(a+j,addv(u,v));st(a+j+h,mulv(subv(u,v),ld(w+j),ld(q+j)));}}
// Barrett reduction: t < P^2, quotient error < 1 before flooring.
constexpr uint64_t MU=(uint64_t(1)<<61)/P;
static VEC __m256i reduce64(__m256i t){
 auto q=_mm256_srli_epi64(_mm256_mul_epu32(_mm256_srli_epi64(t,29),_mm256_set1_epi64x(MU)),32);
 return _mm256_sub_epi64(t,_mm256_mul_epu32(q,_mm256_set1_epi64x(P)));
}
static VEC __m256i mul_any(__m256i x,__m256i y){
 auto even=reduce64(_mm256_mul_epu32(x,y));
 auto odd=reduce64(_mm256_mul_epu32(_mm256_srli_epi64(x,32),_mm256_srli_epi64(y,32)));
 return red(_mm256_blend_epi32(even,_mm256_slli_epi64(odd,32),0xaa));
}
static VEC __m256i reverse8(__m256i x){return _mm256_permutevar8x32_epi32(x,_mm256_setr_epi32(7,6,5,4,3,2,1,0));}
static VEC void spectral8(uint32_t* a,size_t h,size_t j){auto v=mul_any(ld(a+h+j),reverse8(ld(a+2*h-8-j)));st(a+h+j,v);st(a+2*h-8-j,reverse8(v));}
static VEC void products8(const uint32_t* a,const uint32_t* b,uint32_t* out,size_t n){for(size_t i=0;i+8<=n;i+=8)st(out+i,mul_any(ld(a+i),ld(b+i)));}

// Lane-local butterflies. h=1 has unit roots; h=2/4 repeat the root table per group.
template<int H,bool F> static VEC __m256i small(__m256i a,const uint32_t* w,const uint32_t* q){
 const auto idx=_mm256_setr_epi32(0^H,1^H,2^H,3^H,4^H,5^H,6^H,7^H);
 constexpr int mask=H==1?0xaa:(H==2?0xcc:0xf0);
 __m256i v=a;
 if constexpr(H>1){
  auto rw=_mm256_setr_epi32(w[0],w[1],w[2%H],w[3%H],w[0],w[1],w[2%H],w[3%H]);
  auto rq=_mm256_setr_epi32(q[0],q[1],q[2%H],q[3%H],q[0],q[1],q[2%H],q[3%H]);
  if constexpr(!F) v=_mm256_blend_epi32(a,mulv(a,rw,rq),mask);
  auto peer=_mm256_permutevar8x32_epi32(v,idx);
  auto diff=subv(peer,v);
  if constexpr(F) diff=mulv(diff,rw,rq);
  return _mm256_blend_epi32(addv(v,peer),diff,mask);
 }else{
  auto peer=_mm256_permutevar8x32_epi32(v,idx);
  return _mm256_blend_epi32(addv(v,peer),subv(peer,v),mask);
 }
}
template<bool F> static VEC void small_range(uint32_t* a,size_t begin,size_t end,size_t h,bool four,const uint32_t* w,const uint32_t* wq,const uint32_t* z,const uint32_t* zq){
 if(h==4&&four){
  auto zw=ld(z),zqv=ld(zq);
  for(size_t i=begin;i<end;i+=16){auto x=ld(a+i),y=ld(a+i+8);
   if constexpr(F){auto u=addv(x,y),v=mulv(subv(x,y),zw,zqv);st(a+i,small<4,true>(u,w,wq));st(a+i+8,small<4,true>(v,w,wq));}
   else{x=small<4,false>(x,w,wq);y=mulv(small<4,false>(y,w,wq),zw,zqv);st(a+i,addv(x,y));st(a+i+8,subv(x,y));}
  }return;
 }
 for(size_t i=begin;i<end;i+=8){auto x=ld(a+i);
  if(h==1){if(four){if constexpr(F)x=small<1,F>(small<2,F>(x,z,zq),w,wq);else x=small<2,F>(small<1,F>(x,w,wq),z,zq);}else x=small<1,F>(x,w,wq);}
  else if(h==2){if(four){if constexpr(F)x=small<2,F>(small<4,F>(x,z,zq),w,wq);else x=small<4,F>(small<2,F>(x,w,wq),z,zq);}else x=small<2,F>(x,w,wq);}
  else x=small<4,F>(x,w,wq);
  st(a+i,x);
 }
}

// q=floor(w*2^32/P), using reciprocal floor(2^64/P) and one exact correction.
static VEC __m256i shoup8(__m256i w){
 constexpr uint64_t C=UINT64_MAX/P; // equal to floor(2^64/P), since P does not divide 2^64
 auto c=_mm256_set1_epi32(uint32_t(C));
 auto even=_mm256_srli_epi64(_mm256_mul_epu32(w,c),32);
 auto odd=_mm256_mul_epu32(_mm256_srli_epi64(w,32),c);
 auto q=_mm256_add_epi32(_mm256_mullo_epi32(w,_mm256_set1_epi32(uint32_t(C>>32))),_mm256_blend_epi32(even,odd,0xaa));
 auto r=_mm256_sub_epi32(_mm256_setzero_si256(),_mm256_mullo_epi32(q,_mm256_set1_epi32(P)));
 return _mm256_sub_epi32(q,_mm256_cmpgt_epi32(r,_mm256_set1_epi32(P-1)));
}
static VEC void root_block(uint32_t* roots,uint32_t* quot,size_t count,uint32_t w,uint32_t step){
 uint32_t seed[8];for(int i=0;i<8;i++){seed[i]=w;w=mul(w,step);}
 auto v=ld(seed);uint32_t stride=power(step,8);auto sv=_mm256_set1_epi32(stride),sq=_mm256_set1_epi32(uint32_t((uint64_t(stride)<<32)/P));
 size_t i=0;for(;i+8<=count;i+=8){st(roots+i,v);st(quot+i,shoup8(v));v=mulv(v,sv,sq);}
 if(i<count){st(seed,v);for(size_t j=0;j<count-i;j++){roots[i+j]=seed[j];quot[i+j]=uint32_t((uint64_t(seed[j])<<32)/P);}}
}
static VEC void norm(uint32_t* a,size_t n,uint32_t w){auto v=_mm256_set1_epi32(w),q=_mm256_set1_epi32(uint32_t((uint64_t(w)<<32)/P));for(size_t j=0;j<n;j+=8)st(a+j,mulv(ld(a+j),v,q));}
#endif

// M1 diagnostic: new[] owns the allocation; views never own interior pointers.
struct M1Table {
 std::unique_ptr<uint32_t[]> owner; uint32_t* view=nullptr; size_t count=0;
 M1Table(size_t words,bool aligned,size_t offset) {
  if(!words)return;
  constexpr size_t alignment=2u*1024*1024;
  count=words+(aligned?(alignment+64)/sizeof(uint32_t):0);
  owner.reset(new uint32_t[count]); view=owner.get();
  if(aligned){void* p=view;size_t space=count*sizeof(uint32_t);
   if(!std::align(alignment,words*sizeof(uint32_t)+64,p,space))throw std::bad_alloc();
   view=static_cast<uint32_t*>(p)+offset/sizeof(uint32_t);
  }
 }
 uint32_t* get() const noexcept {return view;}
 uint32_t& operator[](size_t i) noexcept {return view[i];}
 const uint32_t& operator[](size_t i) const noexcept {return view[i];}
};

struct Plan {
 size_t n; M1Table roots, quot; uint32_t inv_n; bool simd;
 explicit Plan(size_t size,int threads):n(size),roots(size-1,supports()&&size>=(1u<<23),0),quot(supports()?size-1:0,supports()&&size>=(1u<<23),64),inv_n(power(uint32_t(size),P-2)),simd(supports()) {
  // Generate the largest stage in independent blocks, using exact block seed powers.
  const size_t h=n/2; constexpr size_t tile=8192;
  const uint32_t wlen=power(G,(P-1)/n);
  #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && n>=32768)
  for(long long k=0;k<static_cast<long long>(h);k+=tile){
   size_t j=size_t(k),end=std::min(h,j+tile);uint32_t w=power(wlen,uint32_t(j));
   #if AVX
   if(simd&&end-j>=8){root_block(roots.get()+h-1+j,quot.get()+h-1+j,end-j,w,wlen);continue;}
#endif
   for(;j<end;j++){roots[h-1+j]=w;if(simd)quot[h-1+j]=uint32_t((uint64_t(w)<<32)/P);w=mul(w,wlen);}
  }
  // All earlier stages are even-indexed subsequences of the next larger stage.
  for(size_t g=h/2;g;g/=2){
   #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && g>=16384)
   for(long long j=0;j<static_cast<long long>(g);j++){
    roots[g-1+j]=roots[2*g-1+2*j];if(simd)quot[g-1+j]=quot[2*g-1+2*j];
   }
  }
 }
 // Imported tables are validated by the persistence wrapper before this internal entrypoint.
 Plan(size_t size,const uint32_t* r,const uint32_t* q):n(size),roots(size-1,supports()&&size>=(1u<<23),0),quot(supports()?size-1:0,supports()&&size>=(1u<<23),64),inv_n(power(uint32_t(size),P-2)),simd(supports()) {
  std::copy_n(r,n-1,roots.get());if(simd)std::copy_n(q,n-1,quot.get());
 }
 void stage(std::vector<uint32_t>& a,size_t h,bool forward,bool four,int threads) const {
  auto add=[](uint32_t x,uint32_t y){uint32_t z=x+y;return z>=P?z-P:z;};
  auto sub=[](uint32_t x,uint32_t y){return x>=y?x-y:x+P-y;};
  const size_t stride=(four?4:2)*h,tile=std::min(h,size_t(2048)),tiles=h/tile,tasks=(n/stride)*tiles;
  const auto* w=roots.get()+h-1;const auto* z=four?roots.get()+2*h-1:nullptr;
#if AVX
  if(simd&&h<8&&n>=8){
   constexpr size_t chunk=4096;
   const auto* wq=quot.get()+h-1;const auto* zq=four?quot.get()+2*h-1:nullptr;
   #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && n>=32768)
   for(long long k=0;k<static_cast<long long>(n);k+=chunk){size_t b=k,e=std::min(n,b+chunk);
    if(forward)small_range<true>(a.data(),b,e,h,four,w,wq,z,zq);else small_range<false>(a.data(),b,e,h,four,w,wq,z,zq);
   }return;
  }
#endif
  // Each tile accesses disjoint butterfly indices. The implicit barrier orders stages.
  #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && n>=32768)
  for(long long task=0;task<static_cast<long long>(tasks);++task){
   size_t i=(size_t(task)/tiles)*stride,b=(size_t(task)%tiles)*tile,e=b+tile;
#if AVX
   if(simd&&h>=8){if(four){if(forward)dif_fused(a.data()+i,h,w,quot.get()+h-1,z,quot.get()+2*h-1,b,e);else fused(a.data()+i,h,w,quot.get()+h-1,z,quot.get()+2*h-1,b,e);}else{if(forward)dif_last(a.data()+i,h,w,quot.get()+h-1,b,e);else last(a.data()+i,h,w,quot.get()+h-1,b,e);}continue;}
#endif
   for(size_t j=b;j<e;j++){
    auto a0=a[i+j],a1=a[i+j+h];
    if(!four){if(forward){a[i+j]=add(a0,a1);a[i+j+h]=mul(sub(a0,a1),w[j]);}else{auto v=mul(a1,w[j]);a[i+j]=add(a0,v);a[i+j+h]=sub(a0,v);}continue;}
    auto a2=a[i+j+2*h],a3=a[i+j+3*h];
    if(forward){auto x=add(a0,a2),y=add(a1,a3),u=mul(sub(a0,a2),z[j]),v=mul(sub(a1,a3),z[j+h]);a[i+j]=add(x,y);a[i+j+h]=mul(sub(x,y),w[j]);a[i+j+2*h]=add(u,v);a[i+j+3*h]=mul(sub(u,v),w[j]);}
    else{a1=mul(a1,w[j]);a3=mul(a3,w[j]);auto u=add(a0,a1),v=sub(a0,a1),x=mul(add(a2,a3),z[j]),y=mul(sub(a2,a3),z[j+h]);a[i+j]=add(u,x);a[i+j+2*h]=sub(u,x);a[i+j+h]=add(v,y);a[i+j+3*h]=sub(v,y);}
   }
  }
 }
 void dif(std::vector<uint32_t>& a,int threads) const {size_t len=n;unsigned levels=0;for(size_t k=n;k>1;k>>=1)++levels;if(levels&1){stage(a,n/2,true,false,threads);len/=2;}for(;len>=4;len/=4)stage(a,len/4,true,true,threads);}
 void dit(std::vector<uint32_t>& a,int threads) const {size_t h=1;for(;4*h<=n;h*=4)stage(a,h,false,true,threads);if(h<n)stage(a,h,false,false,threads);}

};
static size_t fft_size(int length){size_t n=1;while(n<size_t(2)*length-1)n<<=1;return n;}
static bool valid_length(int l){return l>=2&&l<=(1<<22)&&l%2==0;}
API void* n093_plan_create(int length) noexcept {try{if(!valid_length(length))return nullptr;return new Plan(fft_size(length),1);}catch(...){return nullptr;}}
API void* n093_plan_create_threads(int length,int threads) noexcept {try{if(!valid_length(length)||threads<1||threads>4)return nullptr;return new Plan(fft_size(length),threads);}catch(...){return nullptr;}}
API int n093_table_check(const void* p) noexcept {
 if(!p)return -1;const Plan& a=*static_cast<const Plan*>(p);
 for(size_t h=1;h<a.n;h*=2){uint32_t w=1,step=power(G,(P-1)/(2*h));for(size_t j=0;j<h;j++){
  if(a.roots[h-1+j]!=w||(a.simd&&a.quot[h-1+j]!=uint32_t((uint64_t(w)<<32)/P)))return -2;w=mul(w,step);
 }}return 0;
}
API void n093_plan_destroy(void* p) noexcept {delete static_cast<Plan*>(p);}
API int n093_execute(const void* p,const uint8_t* bits,int length,uint32_t* out,int threads) noexcept {
 try{
  if(!p||!bits||!out||!valid_length(length)||threads<1||threads>4)return -1;
  const Plan& plan=*static_cast<const Plan*>(p);size_t n=fft_size(length);if(plan.n!=n)return -1;
  std::vector<uint32_t> a(n);uint32_t m=0;
  for(int i=0;i<length;i++){if(bits[i]>1)return -2;m+=bits[i];a[i]=bits[i];}
  if(m!=uint32_t(length/2))return -3;
  plan.dif(a,threads);
  // r=bitrev(k). bitrev(-k) is the reflection of r inside [h,2h), h=highest power of two <=r.
  a[0]=mul(a[0],a[0]);a[1]=mul(a[1],a[1]);
  for(size_t h=2;h<n;h*=2){
 #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && h>=32768)
 for(long long jj=0;jj<static_cast<long long>(h/2)/(plan.simd&&h>=16?8:1);jj++){
#if AVX
 if(plan.simd&&h>=16){spectral8(a.data(),h,size_t(jj)*8);continue;}
#endif
 size_t j=jj;size_t r=h+j,s=2*h-1-j;uint32_t v=mul(a[r],a[s]);a[r]=v;a[s]=v;}}
  // The spectrum is even, so positive-root DIT divided by n gives the inverse.
  plan.dit(a,threads);
#if AVX
  if(plan.simd && n>=8){
 #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1 && n>=32768)
 for(long long k=0;k<static_cast<long long>(n);k+=4096)norm(a.data()+k,std::min(size_t(4096),n-size_t(k)),plan.inv_n);
 }else
#endif
  for(auto& x:a)x=mul(x,plan.inv_n);
  if(a[0]!=m)return -5;
  // Each tile independently counts the removed bits; an exclusive scan supplies its starting state.
  // The second pass writes disjoint output indices and reduces both the total and the earliest error.
  if(threads>1 && length>=100000){
   constexpr int tile=16384; const int blocks=(length-1+tile-1)/tile;
   struct Counts {uint32_t left,right;}; std::vector<Counts> offsets(blocks);
   #pragma omp parallel for schedule(static) num_threads(threads)
   for(int k=0;k<blocks;k++){
    int begin=1+k*tile,end=std::min(length,begin+tile);uint32_t l=0,r=0;
    for(int d=begin;d<end;d++){r+=bits[d-1];l+=bits[length-d];}
    offsets[k]={l,r};
   }
   uint32_t l=m,r=m;
   for(auto& c:offsets){auto v=c;c={l,r};l-=v.left;r-=v.right;}
   uint64_t sum=0; int first_error=2*length;out[length-1]=0;
   #pragma omp parallel for schedule(static) num_threads(threads) reduction(+:sum) reduction(min:first_error)
   for(int k=0;k<blocks;k++){
    int begin=1+k*tile,end=std::min(length,begin+tile);uint32_t left=offsets[k].left,right=offsets[k].right;
    uint64_t subtotal=0;
    for(int d=begin;d<end;d++){
     right-=bits[d-1];left-=bits[length-d];uint32_t v=a[d];
     if(v>left||v>right){first_error=std::min(first_error,2*d);break;}
     if(a[n-d]!=v){first_error=std::min(first_error,2*d+1);break;}
     out[length-1+d]=right-v;out[length-1-d]=left-v;subtotal+=uint64_t(right-v)+left-v;
    }
    sum+=subtotal;
   }
   if(first_error<2*length)return first_error%2?-5:-4;
   return sum==uint64_t(m)*m?0:-5;
  }
  out[length-1]=0;uint32_t left=m,right=m;uint64_t sum=0;
  for(int d=1;d<length;d++){
   right-=bits[d-1];left-=bits[length-d];uint32_t r=a[d];
   if(r>left||r>right)return -4;if(a[n-d]!=r)return -5;
   out[length-1+d]=right-r;out[length-1-d]=left-r;sum+=uint64_t(right-r)+left-r;
  }
  return sum==uint64_t(m)*m?0:-5;
 }catch(...){return -6;}
}
API int overlap_ntt(const uint8_t* bits,int length,uint32_t* out) noexcept {
 if(!bits||!out||!valid_length(length))return -1;
 void* p=n093_plan_create(length);if(!p)return -6;
 int rc=n093_execute(p,bits,length,out,1);n093_plan_destroy(p);return rc;
}

API int n093_products(const uint32_t* a,const uint32_t* b,uint32_t* out,int n) noexcept {
 if(!a||!b||!out||n<0)return -1;
 for(int i=0;i<n;i++)if(a[i]>=P||b[i]>=P)return -2;
 int start=0;
#if AVX
 if(supports()){products8(a,b,out,size_t(n));start=n/8*8;}
#endif
 for(int i=start;i<n;i++)out[i]=mul(a[i],b[i]);return 0;
}

API int n093_export(const void* p,uint32_t* r,uint32_t* q,size_t count) noexcept {
 if(!p||!r)return -1;const auto& a=*static_cast<const Plan*>(p);if(count!=a.n-1||(a.simd&&!q))return -1;
 std::copy_n(a.roots.get(),count,r);if(a.simd)std::copy_n(a.quot.get(),count,q);return 0;
}
API void* n093_import(int length,const uint32_t* r,const uint32_t* q,size_t count) noexcept {
 try{if(!valid_length(length)||!r||(supports()&&!q)||count!=fft_size(length)-1)return nullptr;
 return new Plan(fft_size(length),r,q);}catch(...){return nullptr;}
}

API int m1_layout_info(const void* p,uint64_t* v) noexcept {
 if(!p||!v)return -1; const auto& a=*static_cast<const Plan*>(p);
 v[0]=a.n;v[1]=a.simd;v[2]=reinterpret_cast<uintptr_t>(a.roots.get());v[3]=reinterpret_cast<uintptr_t>(a.quot.get());
 v[4]=reinterpret_cast<uintptr_t>(a.roots.owner.get());v[5]=reinterpret_cast<uintptr_t>(a.quot.owner.get());v[6]=a.roots.count;v[7]=a.quot.count;
 return 0;
}
