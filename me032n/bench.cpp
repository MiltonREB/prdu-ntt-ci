#include "me032n.h"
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
    auto fn=adaptive?me032n_batch:me032m_batch;
    auto start=Clock::now();
    int rc=fn(op,n,rows,a.data(),op?b.data():nullptr,out.data(),result.data(),cap,&used);
    double us=chrono::duration<double,micro>(Clock::now()-start).count();
    assert(!rc && used>=1 && used<=cap);
    for(auto& r:result)assert(!r.status && r.route==321u+op);
    check();return us;
 }
};
int main(){
    omp_set_dynamic(0);
    int cpus=omp_get_num_procs();
    unsigned used=0,team=cpus>=4?4:cpus>=2?2:1;
    fprintf(stderr,"CPUS=%d backend=%d team=%u\n",cpus,me032i_backend(),team);
    assert(team>=2);
    for(int n:{65535,65536,65537,131071,131073,262145,1048577}){
        for(int op=0;op<3;op++){
            Case c(n,op,1);c.data(n+1211000+op);
            for(unsigned w:{1u,2u,4u}){
                c.call(true,w,used);
                assert(used==(n<65536?1:min(w,team)));
            }
            c.a[0]=INT64_MIN;fill(c.out.begin(),c.out.end(),73);
            assert(me032n_batch(op,n,1,c.a.data(),op?c.b.data():nullptr,c.out.data(),
                c.result.data(),4,&used)==2);
            assert(c.result[0].status==2 && c.result[0].route==0 && c.out==V(c.w,73));
        }
    }
    fprintf(stderr,"PASS boundary=63 rejected=21\n");
    puts("n,op,seed,round,M_us,N2_us,N4_us");
    for(int n:{65536,131072,262144,524288,1048576,2097152,4194304}){
        for(int op=0;op<3;op++){
            Case c(n,op,1);
            int methods=team==4?3:2;
            for(int seed=0;seed<3;seed++){
                c.data(n+1234567+100*op+seed);
                for(int r=-1;r<methods;r++){
                    double times[3]{};
                    for(int k=0;k<methods;k++){
                        int id=(k+r+seed+methods)%methods;
                        times[id]=c.call(id!=0,1u<<id,used);
                        assert(used==(1u<<id));
                    }
                    if(r>=0)printf("%d,%d,%d,%d,%.3f,%.3f,%.3f\n",n,op,seed,r,times[0],times[1],times[2]);
                }
            }
            fflush(stdout);
        }
    }
    auto bytes=me032n_workspace(1);
    assert(bytes && !me032n_workspace(0));
    fprintf(stderr,"PASS checked=%zu shared_bytes=%zu after=0\n",checked,bytes);
}
