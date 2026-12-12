// The first DIF stage has a zero upper half. Fuse a second stage for even log2(N).
static VEC void first8(const Plan& plan,uint32_t* a,size_t lo,size_t hi){
    auto r=plan.roots.get(),q=plan.quot.get();
    const size_t N=plan.n,h=N/4;
    if(__builtin_ctzl(N)&1){
        for(size_t i=lo;i<hi;i+=8)
            st(a+2*h+i,mulv(ld(a+i),ld(r+2*h-1+i),ld(q+2*h-1+i)));
    }else{
        for(size_t i=lo;i<hi;i+=8){
            auto x=ld(a+i),y=ld(a+h+i);
            auto u=mulv(x,ld(r+2*h-1+i),ld(q+2*h-1+i));
            auto v=mulv(y,ld(r+3*h-1+i),ld(q+3*h-1+i));
            auto w=ld(r+h-1+i),s=ld(q+h-1+i);
            st(a+i,addv(x,y));
            st(a+h+i,mulv(subv(x,y),w,s));
            st(a+2*h+i,addv(u,v));
            st(a+3*h+i,mulv(subv(u,v),w,s));
        }
    }
}
static VEC void finish(const uint32_t* a,int64_t* dst,size_t N,size_t n,
                       bool pair,size_t t,size_t nt,uint32_t inv){
    size_t count=pair?2*n-1:n,blocks=(count-1)/8;
    size_t left=1+8*(blocks*t/nt),right=1+8*(blocks*(t+1)/nt);
    auto w=_mm256_set1_epi32(inv),q=_mm256_set1_epi32(uint32_t((uint64_t(inv)<<32)/P));
    auto mid=dst+(pair?0:n-1);
    if(!t)mid[0]=scalar_center(a[0],inv);
    for(size_t j=left;j<right;j+=8){
        if(pair)write8(dst+j,reverse8(centered8(ld(a+N-j-7),w,q)));
        else{
            auto z=centered8(ld(a+j),w,q);
            write8(mid+j,z);
            write8(mid-j-7,reverse8(z));
        }
    }
    if(t+1==nt)for(size_t j=right;j<count;j++){
        if(pair)dst[j]=scalar_center(a[N-j],inv);
        else mid[j]=*(mid-j)=scalar_center(a[j],inv);
    }
}
