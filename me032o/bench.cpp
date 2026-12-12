#include "me032o.h"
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
};
#ifdef EXTERNAL
struct External {
    intel::hexl::NTT plan;
    vector<uint64_t>x,y;
    External(int n):plan(2*n,P),x(2*n),y(2*n){}
    void row(Case& c,int r){
        int n=c.n,N=2*n;
        for(int j=0;j<n;j++){
            auto a=c.a[r*n+(c.op==1?j:n-1-j)],b=(c.op?c.b:c.a)[r*n+j];
            x[j]=a<0?a+P:a;y[j]=b<0?b+P:b;
        }
        fill(x.begin()+n,x.end(),0);fill(y.begin()+n,y.end(),0);
        plan.ComputeForward(x.data(),x.data(),1,1);
        plan.ComputeForward(y.data(),y.data(),1,1);
        intel::hexl::EltwiseMultMod(x.data(),x.data(),y.data(),N,P,1);
        plan.ComputeInverse(x.data(),x.data(),1,1);
        for(int j=0;j<c.w;j++)c.out[r*c.w+j]=int64_t(x[j])-(x[j]>P/2?P:0);
    }
};
#endif
int main(){
    omp_set_dynamic(0);
    assert(omp_get_num_procs()>=4);
    fprintf(stderr,"CPUS=%d backend=%d\n",omp_get_num_procs(),me032i_backend());
    unsigned used=0;
    assert(me032o_block(300)==1);
    assert(me032o_compact(2)==1);
    int blocks[]={0,1024,4096,16384};
    for(int n:{65537,131073,65536})for(int count:{1,2,3,4,5})for(int op=0;op<3;op++){
        Case c(n,op,count);c.data(950000+n+count*100+op);
        for(int block:blocks)for(unsigned cap:{2u,4u}){
            assert(!me032o_block(block));
            fill(c.out.begin(),c.out.end(),INT64_MIN);
            assert(!me032o_batch(op,n,count,c.a.data(),op?c.b.data():nullptr,c.out.data(),c.result.data(),cap,&used));
            assert(used==cap);c.check();
        }
        if(count==3){
            c.a[n]=INT64_MIN;fill(c.out.begin(),c.out.end(),73);
            fill(c.ref.begin()+c.w,c.ref.begin()+2*c.w,73);
            assert(me032o_batch(op,n,count,c.a.data(),op?c.b.data():nullptr,c.out.data(),c.result.data(),4,&used)==2);
            assert(c.result[1].status==2 && !c.result[0].status && !c.result[2].status);
            c.check();
        }
    }
    fprintf(stderr,"PASS boundary=360 partial=9\n");
    puts("n,rows,op,seed,round,N_us,O1024_us,O4096_us,O16384_us,HEXL_us,N_workers,O_workers,O_bytes,auto_us");
    for(int n:{65536,262144,1048576,4194304})for(int count:{1,2,3,4,8}){
        if((n==4194304 && count>1)||(n==1048576 && count>4))continue;
        int methods=5;
#ifdef EXTERNAL
        vector<unique_ptr<External>> ext;
        if(count>=4 && (P-1)%(4LL*n)==0){
            for(int t=0;t<4;t++)ext.emplace_back(new External(n));
            methods++;
        }
#endif
        me032o_workspace(1);me032n_workspace(1);me032m_workspace(4,1);
        for(int op:{0,1,2}){
            Case c(n,op,count);
            for(int seed=0;seed<2;seed++){
                c.data(1680000+10*n+count*100+op*10+seed);
                unsigned nw=0,ow=0;
                for(int k=-1;k<methods;k++){
                    double times[6]{};
                    for(int i=0;i<methods;i++){
                        int id=(k+seed+(seed?methods-i:i)+methods)%methods;
                        fill(c.out.begin(),c.out.end(),INT64_MIN);
                        assert(!me032o_compact(id>=1 && id<=3));
                        assert(!me032o_block(id<4?blocks[id]:0));
                        auto start=Clock::now();
                        if(id<5){
                            auto fn=id?me032o_batch:me032n_batch;
                            int rc=fn(op,n,count,c.a.data(),op?c.b.data():nullptr,c.out.data(),c.result.data(),4,&used);
                            assert(!rc);
                            if(id){assert(used==4);ow=used;}else nw=used;
                        }
#ifdef EXTERNAL
                        else{
                            #pragma omp parallel num_threads(4)
                            {
                                assert(omp_get_num_threads()==4);
                                #pragma omp for schedule(static)
                                for(int r=0;r<count;r++)ext[omp_get_thread_num()]->row(c,r);
                            }
                        }
#endif
                        times[id]=chrono::duration<double,micro>(Clock::now()-start).count();
                        c.check();
                    }
                    assert(ow==4);
                    if(k>=0)printf("%d,%d,%d,%d,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%u,%u,%zu,%.3f\n",
                        n,count,op,seed,k,times[0],times[1],times[2],times[3],times[5],nw,ow,me032o_workspace(0),times[4]);
                }
                fflush(stdout);
            }
        }
        size_t o=me032o_workspace(1),base=me032n_workspace(1)+me032m_workspace(4,1);
        assert(!me032o_workspace(0));
        fprintf(stderr,"MEM n=%d count=%d N=%zu O=%zu\n",n,count,base,o);
    }
    fprintf(stderr,"PASS checked=%zu\n",checked);
}
