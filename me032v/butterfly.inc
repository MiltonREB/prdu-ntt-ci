template<bool pair,bool four>
static VEC void end8(const Plan& plan,const uint32_t* a,int64_t* dst,size_t n,size_t lo,size_t hi){
    const size_t N=plan.n,h=N/(four?4:2);
    auto w=plan.roots.get()+h-1,q=plan.quot.get()+h-1;
    auto inv=_mm256_set1_epi32(plan.inv_n);
    auto iq=_mm256_set1_epi32(uint32_t((uint64_t(plan.inv_n)<<32)/P));
    for(size_t j=lo;j<hi;j+=8){
        auto r=ld(w+j),s=ld(q+j);
        auto x=ld(a+j),y=mulv(ld(a+h+j),r,s);
        auto u=addv(x,y),v=subv(x,y);
        if constexpr(four){
            auto z=ld(a+2*h+j),t=mulv(ld(a+3*h+j),r,s);
            auto l=mulv(addv(z,t),ld(w+h+j),ld(q+h+j));
            auto m=mulv(subv(z,t),ld(w+2*h+j),ld(q+2*h+j));
            if constexpr(pair){
                send8<pair>(mulv(subv(u,l),inv,iq),2*h+j,N,n,dst);
                send8<pair>(mulv(subv(v,m),inv,iq),3*h+j,N,n,dst);
            }
            u=addv(u,l);v=addv(v,m);
        }
        send8<pair>(mulv(u,inv,iq),j,N,n,dst);
        if constexpr(pair || four)send8<pair>(mulv(v,inv,iq),h+j,N,n,dst);
    }
}
