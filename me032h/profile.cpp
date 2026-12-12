#include "n0921h.inc"
#include <chrono>
#include <cstdio>
#include <cassert>
#include <random>
using Clock=std::chrono::steady_clock;
int main(){
    std::mt19937 g(320812);
    puts("n,round,fwd_ns,mul_ns,inv_ns");
    for(int n=256;n<=1048576;n*=2){
        size_t N=2*n;
        Plan plan(N,1);
        std::vector<uint32_t> x(N),y(N),a(N),b(N);
        for(int i=0;i<n;i++){x[i]=g()%P;y[i]=g()%P;}
        for(int k=-1;k<9;k++){
            a=x;b=y;
            auto t=Clock::now();plan.dif(a,1);plan.dif(b,1);
            auto u=Clock::now();products8(a.data(),b.data(),a.data(),N);
            auto v=Clock::now();plan.dit(a,1);norm(a.data(),N,plan.inv_n);
            auto w=Clock::now();
            assert(a[0]==mul(x[0],y[0]) && a[2]==mul(x[n-1],y[n-1]) && a[1]==0);
            uint32_t mid=0;
            for(int i=0;i<n;i++)mid=(mid+mul(x[i],y[n-1-i]))%P;
            assert(a[N-n+1]==mid);
            auto ns=[](auto d){return std::chrono::duration<double,std::nano>(d).count();};
            if(k>=0)printf("%d,%d,%.0f,%.0f,%.0f\n",n,k,ns(u-t),ns(v-u),ns(w-v));
        }
    }
}
