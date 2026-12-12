// Only the lower half contains input. Fuse padding with the first DIF layer.
static VEC void padded_dif(const Plan& plan,std::vector<uint32_t>& a,size_t n){
    size_t len=plan.n/2;
    std::fill(a.begin()+n,a.begin()+len,0);
    auto w=plan.roots.get()+len-1,q=plan.quot.get()+len-1;
    for(size_t j=0;j<len;j+=8)
        st(a.data()+len+j,mulv(ld(a.data()+j),ld(w+j),ld(q+j)));
    if(__builtin_ctzl(len)&1){
        plan.stage(a,len/2,true,false,1);
        len/=2;
    }
    for(;len>=4;len/=4)plan.stage(a,len/4,true,true,1);
}
