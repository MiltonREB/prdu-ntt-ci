#include "me032g.h"
#include "me032.h"
#include <atcoder/convolution>
#include <algorithm>
#include <chrono>
#include <memory>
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

#include "me032i.h"
#include "me032j.h"
#include "me032k_auto.h"
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#endif
using Clock=std::chrono::steady_clock;
constexpr int64_t prime=998244353;
static double elapsed(Clock::time_point t){return std::chrono::duration<double,std::nano>(Clock::now()-t).count();}
int main(){
    const bool wide=__builtin_cpu_supports("avx512f");
    fprintf(stderr,"AVX512F=%d IFMA_available=%d\n",int(wide),int(bool(__builtin_cpu_supports("avx512ifma"))));
    fprintf(stderr,"backend=%d\n",me032i_backend());
    fprintf(stderr,"J small=%d large=%d\n",me032j_backend(1,512),me032j_backend(1,1024));
    assert(me032k_tune(0)==-1 && me032k_tune(4194305)==-1);
    assert(me032k_tune(257)==0 && me032k_tune(524288)==0);
    size_t checked=0,direct=0,tests=0;
    std::mt19937 gen(322100);
    for(int n:{256,257,1023,1026,511,512,1025,4097,65535,65536,65537,131073,1048576,1048577,2097152,4194304,1024}){
        V a(n),b(n),x(2*n-1),y(x.size());
        int peak=1;while(int64_t(peak+1)*(peak+1)*n<=prime/2)peak++;
        for(int i=0;i<n;i++){a[i]=(gen()%2?peak:-peak);b[i]=(gen()%2?peak:-peak);}
        for(int op=0;op<3;op++){
            unsigned used=0;IResult row{};
            assert(!me032k_auto_batch(op,n,1,a.data(),op?b.data():nullptr,x.data(),&row,1,&used));
            assert(row.route==321u+op && used==1);
            acl(a.data(),b.data(),y.data(),n,op);assert(x==y);
            checked+=x.size();tests++;
        }
        if(n>4096){
            a[0]=peak+1;IResult row{};unsigned used=0;
            std::fill(x.begin(),x.end(),73);
            assert(me032k_auto_batch(0,n,1,a.data(),nullptr,x.data(),&row,1,&used)==2);
            assert(row.status==2&&row.route==0&&x==V(x.size(),73));
        }
    }
    {
        unsigned used=0;IResult r{};int64_t a=1,b=0;
        assert(me032k_auto_batch(0,4194305,1,&a,nullptr,&b,&r,1,&used)==1);
    }
    {
        constexpr int n=4194304;
        V a(n,10),b(n,-10),out(2*n-1);
        unsigned used=0;IResult row{};
        for(int op=0;op<3;op++){
            assert(!me032k_auto_batch(op,n,1,a.data(),op?b.data():nullptr,out.data(),&row,1,&used));
            for(int j=0;j<2*n-1;j++)assert(out[j]==(op?-100LL:100LL)*(n-abs(n-1-j)));
        }
        fprintf(stderr,"PASS triangular=25165821\n");
    }
    puts("n,seed,round,I_ns,J_ns,K_ns,HEXL_ns,choice,tune_ns");
    for(int n:{256,512,1024,2048,4096,8192,16384,32768,65536,131072,262144,524288,1048576,2097152,4194304}){
        const int N=2*n,w=N-1;
        V a(n),b(n),ref(w),out(w);
#ifdef EXTERNAL
        const bool compatible=(prime-1)%(2LL*N)==0;
        std::unique_ptr<intel::hexl::NTT> hex;
        if(compatible)hex=std::make_unique<intel::hexl::NTT>(N,prime);
        else fprintf(stderr,"HEXL excluded n=%d N=%d: 2N does not divide p-1\n",n,N);
        std::vector<uint64_t> u(N),v(N);
#endif
        assert(me032k_choice(n)==0);
        auto start=Clock::now();
        int choice=me032k_tune(n);
        double cost=elapsed(start);
        assert(choice>=0 && choice==me032k_choice(n));
        if(!me032i_backend() || n>262144)assert(!choice);
        int seeds=n<=65536?5:3;
        for(int seed=0;seed<seeds;seed++){
            std::mt19937 rng(322101+seed+101*n);
            int limit=n<=65536?30:n<=1048576?20:n==2097152?15:10;
            for(auto vec:{&a,&b})for(auto& val:*vec)val=int(rng()%(2*limit+1))-limit;
            const auto savedA=a,savedB=b;
            acl(a.data(),b.data(),ref.data(),n,1);
            for(int j:{0,1,n/2,n-1,n,w-2,w-1}){
                int64_t sum=0;
                for(int i=std::max(0,j-n+1);i<=std::min(j,n-1);i++)sum+=a[i]*b[j-i];
                assert(sum==ref[j]);direct++;
            }
            auto timed=[&](int id){
                unsigned used=0;IResult row{};int rc=0;
                std::fill(out.begin(),out.end(),INT64_MIN);
                auto t=Clock::now();
                if(id==0)rc=me032i_batch(1,n,1,a.data(),b.data(),out.data(),&row,1,&used);
                if(id==1)rc=me032j_batch(1,n,1,a.data(),b.data(),out.data(),&row,1,&used);
                if(id==2)rc=me032k_auto_batch(1,n,1,a.data(),b.data(),out.data(),&row,1,&used);
#ifdef EXTERNAL
                if(id==3){
                    for(int i=0;i<n;i++){u[i]=a[i]<0?a[i]+prime:a[i];v[i]=b[i]<0?b[i]+prime:b[i];}
                    std::fill(u.begin()+n,u.end(),0);std::fill(v.begin()+n,v.end(),0);
                    hex->ComputeForward(u.data(),u.data(),1,1);hex->ComputeForward(v.data(),v.data(),1,1);
                    intel::hexl::EltwiseMultMod(u.data(),u.data(),v.data(),N,prime,1);
                    hex->ComputeInverse(u.data(),u.data(),1,1);
                    for(int i=0;i<w;i++)out[i]=int64_t(u[i])-(u[i]>prime/2?prime:0);
                }
#endif
                double ns=elapsed(t);
                if(rc || a!=savedA || b!=savedB || out!=ref){
                    auto j=std::mismatch(out.begin(),out.end(),ref.begin()).first-out.begin();
                    fprintf(stderr,"FAIL id=%d n=%d seed=%d rc=%d index=%ld\n",id,n,seed,rc,long(j));
                    abort();
                }
                if(id!=3)assert(used==1 && row.route==322);
                checked+=ref.size();return ns;
            };
#ifdef EXTERNAL
            const int engines=compatible?4:3;
#else
            constexpr int engines=3;
#endif
            for(int i=0;i<engines;i++)timed(i);
            for(int k=0;k<2*engines;k++){
                double ns[4]={};
                for(int i=0;i<engines;i++){
                    int id=(seed+k+(seed%2?engines-i:i))%engines;ns[id]=timed(id);
                }
                printf("%d,%d,%d,%.0f,%.0f,%.0f,%.0f,%c,%.0f\n",n,seed,k,ns[0],ns[1],ns[2],ns[3],choice?'J':'I',cost);
            }
            fflush(stdout);
        }
    }
    me032k_reset();
    for(int p=8;p<=22;p++)assert(me032k_choice(1u<<p)==0);
    fprintf(stderr,"PASS boundary=%zu checked=%zu direct=%zu\n",tests,checked,direct);
}
