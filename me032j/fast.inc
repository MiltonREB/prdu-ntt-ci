// For equal lengths n >= 256, n <= N/2. Only initialize the lower half.
// DIF on (x,0) is (x,x*w). For even log2(N), also fuse the next layer.
__attribute__((target("avx512f,avx2")))
static void padded_dif(const Plan& plan,std::vector<uint32_t>& a,size_t n){
    using namespace h512;
    const size_t N=plan.n,half=N/2;
    std::fill(a.begin()+n,a.begin()+half,0);
    const auto r=plan.roots.get(),q=plan.quot.get();
    size_t len;
    if(__builtin_ctzl(N)&1){
        for(size_t i=0;i<half;i+=16){
            Z x=read(a.data()+i);
            put(a.data()+half+i,times(x,read(r+half-1+i),read(q+half-1+i)));
        }
        len=half;
    }else{
        const auto p=_mm512_set1_epi32(P);
        const size_t h=N/4;
        for(size_t i=0;i<h;i+=16){
            auto b=a.data()+i;
            Z x=read(b),y=read(b+h);
            Z u=times(x,read(r+2*h-1+i),read(q+2*h-1+i));
            Z v=times(y,read(r+3*h-1+i),read(q+3*h-1+i));
            Z w=read(r+h-1+i),s=read(q+h-1+i);
            put(b,reduce(plus(x,y)));
            put(b+h,times(minus(plus(x,p),y),w,s));
            put(b+2*h,reduce(plus(u,v)));
            put(b+3*h,times(minus(plus(u,p),v),w,s));
        }
        len=h;
    }
    for(;len>16;len/=4)plan.stage(a,len/4,true,true,1);
    block16<true>(a.data(),N,r,q);
}
