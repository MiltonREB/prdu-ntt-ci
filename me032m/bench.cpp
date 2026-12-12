#include "me032m.h"
#include <atcoder/convolution>
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <random>
#include <omp.h>
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#endif
using namespace std;
using Clock=chrono::steady_clock;
using V=vector<int64_t>;
using Z=atcoder::modint998244353;
constexpr int64_t P=998244353;
size_t checked=0;
struct Case{
 int n,op,rows,w;
 V a,b,ref,out;
 vector<IResult> result;
 Case(int n,int op,int rows):n(n),op(op),rows(rows),w(2*n-1),a(n*rows),b(n*rows),ref(w*rows),out(w*rows),result(rows){}
 void data(int seed){
    mt19937 gen(seed);
    for(auto p:{&a,&b})for(auto& v:*p)v=int(gen()%21)-10;
    for(int r=0;r<rows;r++){
        vector<Z>x(n),y(n);
        for(int j=0;j<n;j++){
            x[j]=a[r*n+(op==1?j:n-1-j)];
            y[j]=(op?b:a)[r*n+j];
        }
        auto z=atcoder::convolution(move(x),move(y));
        for(int j=0;j<w;j++){
            int64_t v=z[j].val();ref[r*w+j]=v-(v>P/2?P:0);
        }
    }
 }
 void check(){
    assert(out==ref);checked+=ref.size();
 }
 double call(bool adaptive,unsigned cap,unsigned& used){
    fill(out.begin(),out.end(),INT64_MIN);
    auto fn=adaptive?me032m_batch:me032l_batch;
    auto start=Clock::now();
    int rc=fn(op,n,rows,a.data(),op?b.data():nullptr,out.data(),result.data(),cap,&used);
    double us=chrono::duration<double,micro>(Clock::now()-start).count();
    assert(!rc && used>=1 && used<=cap);
    for(auto& r:result)assert(!r.status && r.route==321u+op);
    check();return us;
 }
};
int main(int argc,char** argv){
 omp_set_dynamic(0);
 int cpus=omp_get_num_procs();
 unsigned team=cpus>=4?4:cpus>=2?2:1,used=0;
 fprintf(stderr,"CPUS=%d backend=%d team=%u\n",cpus,me032i_backend(),team);
 if(argc==2){
    unsigned expected=cpus<2?1:(me032i_backend() && argv[1][0]=='P'?1:2);
    for(int op=0;op<3;op++){
        Case c(256,op,8);c.data(951+op);c.call(true,4,used);
        assert(used==expected);
    }
    fprintf(stderr,"POLICY %s workers=%u PASS\n",argv[1],used);
    return 0;
 }
 puts("kind,n,op,round,one_us,two_us,four_us,M_us,selected,HEXL_us");
 for(int n:{256,2048,16384,65536})for(int op:{0,1,2}){
    Case c(n,op,8);
    c.data(n+99000+op);
    me032m_learn();
    unsigned maxteam=n==256?min(2u,team):team;
    int options=maxteam==4?3:maxteam==2?2:1;
    for(int k=0;k<6*options;k++){
        double t=c.call(true,4,used);
        printf("train,%d,%d,%d,0,0,0,%.3f,%u,0\n",n,op,k,t,used);
    }
    if(team>1)assert(me032m_selected());
    for(int r=0;r<8;r++){
        if(r%4==0)c.data(n+420000+op+10*r);
        double times[4]{};
        unsigned selected=0;
        for(int i=0;i<=options;i++){
            int id=(r+i)%(options+1);
            bool adaptive=id==options;
            unsigned cap=adaptive?4:1u<<id;
            times[adaptive?3:id]=c.call(adaptive,cap,used);
            if(adaptive)selected=used;
            else assert(used==cap);
        }
        assert(selected==(team==1?1:me032m_selected()));
        printf("batch,%d,%d,%d,%.3f,%.3f,%.3f,%.3f,%u,0\n",n,op,r,times[0],times[1],times[2],times[3],selected);
    }
    // Independent end-to-end series, alternating which method goes first.
    for(int rep=0;rep<4;rep++){
        c.data(n+880000+op+rep*10);
        double times[2]{};unsigned default_used=0;
        for(int k=0;k<2;k++){
            int id=(k+rep)%2;
            fill(c.out.begin(),c.out.end(),INT64_MIN);
            auto fn=id?me032m_batch:me032l_batch;
            auto start=Clock::now();
            if(id)me032m_reset();
            for(int j=0;j<32;j++){
                int rc=fn(op,n,8,c.a.data(),op?c.b.data():nullptr,c.out.data(),c.result.data(),4,&used);
                assert(!rc);
            }
            times[id]=chrono::duration<double,micro>(Clock::now()-start).count();
            if(id)default_used=used;
            c.check();
        }
        printf("series,%d,%d,%d,0,0,%.3f,%.3f,%u,0\n",n,op,rep,times[0],times[1],default_used);
    }
 }
 size_t before=me032m_workspace(team,1),after=me032m_workspace(team,0);
 fprintf(stderr,"CACHE batch=%zu after=%zu\n",before,after);
 assert(before && !after);
 for(int n:{65536,262144,1048576,2097152,4194304}){
#ifdef EXTERNAL
    const int N=2*n;
    unique_ptr<intel::hexl::NTT> plan;
    if((P-1)%(2LL*N)==0)plan=make_unique<intel::hexl::NTT>(N,P);
    vector<uint64_t> x(N),y(N);
#endif
    for(int op:{0,1,2}){
        Case c(n,op,1);
        assert(!me032l_begin(n,4,nullptr));
        c.data(n+620000+op);c.call(true,4,used);
        for(int r=-1;r<4;r++){
            if(r==2)c.data(n+660000+op);
            double m=0,h=0;
            for(int k=0;k<2;k++){
                if((k+r+1)%2==0){m=c.call(true,4,used);assert(used==1);}
#ifdef EXTERNAL
                else if(plan){
                    fill(c.out.begin(),c.out.end(),INT64_MIN);
                    auto t=Clock::now();
                    for(int j=0;j<n;j++){
                        auto a=c.a[op==1?j:n-1-j],b=(op?c.b:c.a)[j];
                        x[j]=a<0?a+P:a;y[j]=b<0?b+P:b;
                    }
                    fill(x.begin()+n,x.end(),0);fill(y.begin()+n,y.end(),0);
                    plan->ComputeForward(x.data(),x.data(),1,1);
                    plan->ComputeForward(y.data(),y.data(),1,1);
                    intel::hexl::EltwiseMultMod(x.data(),x.data(),y.data(),N,P,1);
                    plan->ComputeInverse(x.data(),x.data(),1,1);
                    for(int j=0;j<c.w;j++)c.out[j]=int64_t(x[j])-(x[j]>P/2?P:0);
                    h=chrono::duration<double,micro>(Clock::now()-t).count();
                    c.check();
                }
#endif
            }
            if(r>=0)printf("single,%d,%d,%d,0,0,0,%.3f,1,%.3f\n",n,op,r,m,h);
        }
        fflush(stdout);
    }
 }
 size_t bytes=me032m_workspace(1,1);
 assert(bytes && !me032m_workspace(1,0));
 fprintf(stderr,"PASS checked=%zu single_bytes=%zu after=0\n",checked,bytes);
}
