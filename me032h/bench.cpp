#include "me032g.h"
#include "me032.h"
#include <atcoder/convolution>
#include <algorithm>
#include <chrono>
#include <random>
#include <cassert>
#include <cstdio>
#include <omp.h>
using V=std::vector<int64_t>;
using M=atcoder::modint998244353;
void acl(const int64_t* a,const int64_t* b,int64_t* out,int n,int op){
    std::vector<M> x(n),y(n);
    for(int j=0;j<n;j++){x[j]=a[op==1?j:n-1-j];y[j]=op?b[j]:a[j];}
    auto z=atcoder::convolution(std::move(x),std::move(y));
    for(int j=0;j<2*n-1;j++){
        int v=z[j].val();out[j]=v>499122176?v-998244353:v;
    }
}
#include "me032h.h"
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#endif
using Clock=std::chrono::steady_clock;
constexpr int64_t prime=998244353;
static double elapsed(Clock::time_point t){return std::chrono::duration<double,std::nano>(Clock::now()-t).count();}
int main(){
    const bool wide=__builtin_cpu_supports("avx512f");
    fprintf(stderr,"AVX512F=%d IFMA_available=%d\n",int(wide),int(bool(__builtin_cpu_supports("avx512ifma"))));
    size_t checked=0,direct=0,tests=0;
    std::mt19937 gen(320800);
    for(int n:{256,257,511,512,1025,4097,65535,65536,65537,131073,1048576,1024}){
        V a(n),b(n),x(2*n-1),y(x.size());
        int peak=1;while(int64_t(peak+1)*(peak+1)*n<=prime/2)peak++;
        for(int i=0;i<n;i++){a[i]=(gen()%2?peak:-peak);b[i]=(gen()%2?peak:-peak);}
        for(int op=0;op<3;op++){
            unsigned used=0;HResult row{};
            assert(!me032h_batch(op,n,1,a.data(),op?b.data():nullptr,x.data(),&row,1,&used));
            assert(row.route==321u+op && used==1);
            acl(a.data(),b.data(),y.data(),n,op);assert(x==y);
            checked+=x.size();tests++;
        }
        if(n>4096){
            a[0]=peak+1;HResult row{};unsigned used=0;
            std::fill(x.begin(),x.end(),73);
            assert(me032h_batch(0,n,1,a.data(),nullptr,x.data(),&row,1,&used)==2);
            assert(row.status==2&&row.route==0&&x==V(x.size(),73));
        }
    }
    puts("n,seed,round,G_ns,H_ns,HEXL_ns,hex_fwd_ns,hex_mul_ns,hex_inv_ns");
    for(int n:{256,512,1024,2048,4096,8192,16384,32768,65536,131072,262144,524288,1048576}){
        const int N=2*n,w=N-1;
        V a(n),b(n),ref(w),out(w);
#ifdef EXTERNAL
        intel::hexl::NTT hex(N,prime);
        std::vector<uint64_t> u(N),v(N);
#endif
        int seeds=n<=65536?5:3;
        for(int seed=0;seed<seeds;seed++){
            std::mt19937 rng(320801+seed+101*n);
            int limit=n<=65536?30:20;
            for(auto vec:{&a,&b})for(auto& val:*vec)val=int(rng()%(2*limit+1))-limit;
            const auto savedA=a,savedB=b;
            acl(a.data(),b.data(),ref.data(),n,1);
            for(int j:{0,1,n/2,n-1,n,w-2,w-1}){
                int64_t sum=0;
                for(int i=std::max(0,j-n+1);i<=std::min(j,n-1);i++)sum+=a[i]*b[j-i];
                assert(sum==ref[j]);direct++;
            }
            auto timed=[&](int id,double* stats){
                unsigned used=0;GResult g{};HResult h{};int rc=0;
                std::fill(out.begin(),out.end(),INT64_MIN);
                auto t=Clock::now();
                if(id==0)rc=me032g_batch(1,n,1,a.data(),b.data(),out.data(),&g,1,&used);
                if(id==1)rc=me032h_batch(1,n,1,a.data(),b.data(),out.data(),&h,1,&used);
#ifdef EXTERNAL
                if(id==2){
                    for(int i=0;i<n;i++){u[i]=a[i]<0?a[i]+prime:a[i];v[i]=b[i]<0?b[i]+prime:b[i];}
                    std::fill(u.begin()+n,u.end(),0);std::fill(v.begin()+n,v.end(),0);
                    auto tick=t;if(stats)tick=Clock::now();
                    hex.ComputeForward(u.data(),u.data(),1,1);hex.ComputeForward(v.data(),v.data(),1,1);
                    if(stats){stats[0]=elapsed(tick);tick=Clock::now();}
                    intel::hexl::EltwiseMultMod(u.data(),u.data(),v.data(),N,prime,1);
                    if(stats){stats[1]=elapsed(tick);tick=Clock::now();}
                    hex.ComputeInverse(u.data(),u.data(),1,1);
                    if(stats)stats[2]=elapsed(tick);
                    for(int i=0;i<w;i++)out[i]=int64_t(u[i])-(u[i]>prime/2?prime:0);
                }
#endif
                double ns=elapsed(t);
                assert(!rc && a==savedA && b==savedB && out==ref);
                if(id!=2)assert(used==1 && (id?h.route:g.route)==322);
                checked+=ref.size();return ns;
            };
#ifdef EXTERNAL
            constexpr int engines=3;
#else
            constexpr int engines=2;
#endif
            for(int i=0;i<engines;i++)timed(i,nullptr);
            for(int k=0;k<6;k++){
                double ns[3]={},stats[3]={};
                for(int i=0;i<engines;i++){
                    int id=(seed+k+(k<3?i:engines-i))%engines;ns[id]=timed(id,nullptr);
                }
                if(engines==3)timed(2,stats);
                printf("%d,%d,%d,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f\n",n,seed,k,ns[0],ns[1],ns[2],stats[0],stats[1],stats[2]);
            }
        }
    }
    fprintf(stderr,"PASS boundary=%zu checked=%zu direct=%zu\n",tests,checked,direct);
}
