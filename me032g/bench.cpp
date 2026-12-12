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
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#include <flint/nmod_poly.h>
#endif
constexpr int64_t P=998244353;
int main(){
    omp_set_dynamic(0);
    int capacity=omp_get_num_procs();
    assert(capacity>=2);
    size_t checked=0,direct=0;
    std::vector<int> sizes={256,512,1024,2048,4096,4097,8192,16384,32768,65536};
#ifdef EXTERNAL
    puts("n,seed,round,G,ACL,HEXL,FLINT");
#else
    puts("op,n,seed,round,used,G1,G2,Gauto,ACLmatched");
    for(int n:{4097,65536}){
        V x(n,0),y(2*n-1,77);
        GResult r{};unsigned used=0;
        assert(!me032g_batch(0,n,1,x.data(),nullptr,y.data(),&r,4,&used)&&used==1);
        assert(y==V(2*n-1,0));
        for(int64_t val:{INT64_MIN,INT64_MAX,int64_t(1000)}){
            x.back()=val;
            assert(me032g_batch(0,n,1,x.data(),nullptr,y.data(),&r,4,&used)==2);
            assert(r.status==2 && r.route==0 && y==V(2*n-1,0));
        }
        x.back()=-1;
        assert(!me032g_batch(0,n,1,x.data(),nullptr,y.data(),&r,4,&used));
        assert(y[n-1]==1 && std::count(y.begin(),y.end(),0)==2*n-2);
    }
#endif
    for(int n:sizes){
        int w=2*n-1;
#ifdef EXTERNAL
        constexpr int k=1,start=1,end=2;
        int N=1;while(N<w)N*=2;
        intel::hexl::NTT plan(N,P);
        std::vector<uint64_t> u(N),v(N);
        nmod_t mod;nmod_init(&mod,P);
        std::vector<mp_limb_t> ax(n),bx(n),cx(w);
        int reps=5;
#else
        constexpr int k=8,start=0,end=3;
        int reps=n==256?100:n<=4096?10:3;
#endif
        for(int seed=0;seed<reps;seed++){
            std::mt19937 rng(320700+seed+101*n);
            V a(n*k),b(n*k),out(w*k),ref(w*k);
            for(auto p:{&a,&b})for(auto& x:*p)x=int(rng()%61)-30;
            auto A=a,B=b;
            for(int op=start;op<end;op++){
                for(int i=0;i<k;i++)acl(a.data()+i*n,b.data()+i*n,ref.data()+i*w,n,op);
                for(int j:{0,1,n/2,n-1,n,w-2,w-1}){
                    int64_t sum=0;
                    for(int i=std::max(0,j-n+1);i<=std::min(j,n-1);i++)
                        sum+=a[op==1?i:n-1-i]*(op?b[j-i]:a[j-i]);
                    assert(sum==ref[j]);direct++;
                }
                unsigned team=1;
                auto run=[&](int id){
                    std::fill(out.begin(),out.end(),INT64_MIN);
                    GResult rows[k]{};unsigned used=0;int rc=0;
                    auto t=std::chrono::steady_clock::now();
#ifdef EXTERNAL
                    if(id==0)rc=me032g_batch(1,n,1,a.data(),b.data(),out.data(),rows,1,&used);
                    if(id==1)acl(a.data(),b.data(),out.data(),n,1);
                    if(id==2){
                        for(int i=0;i<n;i++){u[i]=a[i]<0?a[i]+P:a[i];v[i]=b[i]<0?b[i]+P:b[i];}
                        std::fill(u.begin()+n,u.end(),0);std::fill(v.begin()+n,v.end(),0);
                        plan.ComputeForward(u.data(),u.data(),1,1);
                        plan.ComputeForward(v.data(),v.data(),1,1);
                        intel::hexl::EltwiseMultMod(u.data(),u.data(),v.data(),N,P,1);
                        plan.ComputeInverse(u.data(),u.data(),1,1);
                        for(int j=0;j<w;j++)out[j]=int64_t(u[j])-(u[j]>P/2?P:0);
                    }
                    if(id==3){
                        for(int i=0;i<n;i++){ax[i]=a[i]<0?a[i]+P:a[i];bx[i]=b[i]<0?b[i]+P:b[i];}
                        _nmod_poly_mul(cx.data(),ax.data(),n,bx.data(),n,mod);
                        for(int j=0;j<w;j++)out[j]=int64_t(cx[j])-(cx[j]>P/2?P:0);
                    }
#else
                    if(id<3)rc=me032g_batch(op,n,k,a.data(),op?b.data():nullptr,out.data(),rows,1u<<id,&used);
                    else{
                        #pragma omp parallel num_threads(team)
                        {
                            #pragma omp master
                            used=omp_get_num_threads();
                            #pragma omp for schedule(static)
                            for(int i=0;i<k;i++)acl(a.data()+i*n,b.data()+i*n,out.data()+i*w,n,op);
                        }
                    }
#endif
                    double ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-t).count();
                    assert(!rc && a==A && b==B && out==ref);
#ifndef EXTERNAL
                    if(id==2)team=used;
                    assert(used==(id==0?1u:id==1?2u:capacity>=4&&n>=2048?4u:2u));
                    if(id<3)for(auto row:rows)assert(row.route==321u+op);
#else
                    if(id==0)assert(rows[0].route==322 && used==1);
#endif
                    checked+=ref.size();return ns;
                };
                for(int i=0;i<4;i++)run(i);
                for(int r=0;r<4;r++){
                    double ns[4];int order[]={0,1,3,2};
                    for(int i:order){int id=(i+seed+r)%4;ns[id]=run(id);}
#ifdef EXTERNAL
                    printf("%d,%d,%d,",n,seed,r);
#else
                    printf("%s,%d,%d,%d,%u,",op==0?"auto":op==1?"poly":"cross",n,seed,r,team);
#endif
                    printf("%.0f,%.0f,%.0f,%.0f\n",ns[0],ns[1],ns[2],ns[3]);
                }
            }
        }
    }
    fprintf(stderr,"PASS checked=%zu independent_samples=%zu available=%d\n",checked,direct,capacity);
}
