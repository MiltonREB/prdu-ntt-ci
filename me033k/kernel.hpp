// The input occupies exactly the first half. The first DIF butterfly
// (x,0) -> (x,x*w) is evaluated while mapping signed coefficients.
static void linear_k(const Plan& p,uint32_t* a,uint32_t* b,
 const int32_t* u,const int32_t* v,int32_t* out,bool corr,int threads){
 const size_t n=p.n,l=n/2;
 assert(n>=8192 && !(n&(n-1)));
 const uint32_t *r=p.roots.get(),*q=p.quot.get();
 const bool odd=__builtin_ctzl(l)&1;
 const size_t top=odd?l/2:l,block=std::min(top,size_t(4096));
 const auto mod=_mm256_set1_epi32(P);
 const auto scale=_mm256_set1_epi32(p.inv_n),sq=_mm256_set1_epi32(uint32_t((uint64_t(p.inv_n)<<32)/P));
 #pragma omp parallel num_threads(threads) if(threads>1)
 {
 #pragma omp for schedule(static)
 for(size_t j=0;j<l;j+=8){
   auto x=_mm256_loadu_si256((const __m256i*)(u+(corr?l-j-8:j)));
   auto y=_mm256_loadu_si256((const __m256i*)(v+j));
   if(corr)x=reverse8(x);
   x=_mm256_add_epi32(x,_mm256_and_si256(mod,_mm256_srai_epi32(x,31)));
   y=_mm256_add_epi32(y,_mm256_and_si256(mod,_mm256_srai_epi32(y,31)));
   auto w=ld(r+l-1+j),wq=ld(q+l-1+j);
   st(a+j,x);st(a+j+l,mulv(x,w,wq));
   st(b+j,y);st(b+j+l,mulv(y,w,wq));
 }
 if(odd){
   #pragma omp for schedule(static)
   for(size_t j=0;j<l;j+=512){
     size_t start=j%top,off=2*(j-start);
     for(auto ptr:{a,b})dif_last(ptr+off,top,r+top-1,q+top-1,start,start+std::min(top,size_t(512)));
   }
 }
 for(size_t len=top;len>block;len/=4){
   size_t h=len/4;
   #pragma omp for schedule(static)
   for(size_t j=0;j<n/4;j+=512){
     size_t start=j%h,off=(j-start)*4;
     for(auto ptr:{a,b})dif_fused(ptr+off,h,r+h-1,q+h-1,r+2*h-1,q+2*h-1,start,start+512);
   }
 }
 // All remaining stages, pointwise product and early inverse stages
 // are private to a block, with no barrier between local stages.
 #pragma omp for schedule(static)
 for(size_t base=0;base<n;base+=block){
   for(auto ptr:{a+base,b+base}){
     for(size_t h=block/4;h>=16;h/=4){
       if(!force_avx2)h512::stage<true>(ptr,block,h,true,r,q);
       else for(size_t i=0;i<block;i+=4*h)dif_fused(ptr+i,h,r+h-1,q+h-1,r+2*h-1,q+2*h-1,0,h);
     }
     if(!force_avx2)h512::block16<true>(ptr,block,r,q);
     else for(size_t h:{4,1})small_range<true>(ptr,0,block,h,true,r+h-1,q+h-1,r+2*h-1,q+2*h-1);
   }
   auto x=a+base;
   if(force_avx2)products8(x,b+base,x,block);
   else h512::products_ifma(x,b+base,block);
   if(!force_avx2)h512::block16<false>(x,block,r,q);
   else for(size_t h:{1,4})small_range<false>(x,0,block,h,true,r+h-1,q+h-1,r+2*h-1,q+2*h-1);
   for(size_t h=16;h<block;h*=4){
     if(!force_avx2)h512::stage<false>(x,block,h,true,r,q);
     else for(size_t i=0;i<block;i+=4*h)fused(x+i,h,r+h-1,q+h-1,r+2*h-1,q+2*h-1,0,h);
   }
 }
 for(size_t h=block;h<top;h*=4){
   #pragma omp for schedule(static)
   for(size_t j=0;j<n/4;j+=512){
     size_t start=j%h,off=(j-start)*4;
     fused(a+off,h,r+h-1,q+h-1,r+2*h-1,q+2*h-1,start,start+512);
   }
 }
 if(odd){
   #pragma omp for schedule(static)
   for(size_t j=0;j<l;j+=512){
     size_t start=j%top;
     last(a+2*(j-start),top,r+top-1,q+top-1,start,start+std::min(top,size_t(512)));
   }
 }
 #pragma omp for schedule(static)
 for(size_t j=0;j<l;j+=8){
   auto x=ld(a+j),y=mulv(ld(a+l+j),ld(r+l-1+j),ld(q+l-1+j));
   for(size_t off:{j,l+j}){
     auto z=mulv(off==j?addv(x,y):subv(x,y),scale,sq);
     z=_mm256_sub_epi32(z,_mm256_and_si256(_mm256_cmpgt_epi32(z,_mm256_set1_epi32(P/2)),mod));
     if(off)_mm256_storeu_si256((__m256i*)(out+n-off-7),reverse8(z));
     else{int32_t tmp[8];_mm256_storeu_si256((__m256i*)tmp,z);out[0]=tmp[0];for(int k=1;k<8;k++)out[n-k]=tmp[k];}
   }
 }
 }
}
