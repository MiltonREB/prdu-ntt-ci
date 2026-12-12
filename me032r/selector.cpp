#include "me032r.h"
#include "me032j.h"
#include <algorithm>
#include <chrono>
#include <ctime>
#include <omp.h>

namespace {
struct Profile {
    size_t n,count;
    unsigned mode,op,cap,step;
    int choice=-1;
    double wall[2][5],cpu[2][5];
};
thread_local Profile p{};
double median(double (&a)[5]){
    std::sort(a,a+5);
    return a[2];
}
int choose(){
    double w0=median(p.wall[0]), w1=median(p.wall[1]);
    double c0=median(p.cpu[0]), c1=median(p.cpu[1]);
    if(w0<=0 || w1<=0) return 0;
    if(p.mode==R_SPEED) return w1<0.98*w0;
    if(c0<=0 || c1<=0) return 0;
    if(p.mode==R_EFFICIENCY) return w1<=1.05*w0 && c1<=0.70*c0;
    return w1<=1.02*w0 && 0.8*w1/w0+0.2*c1/c0<0.98;
}
}
extern "C" void me032r_reset(){p=Profile{};prdu_p_reset();}
extern "C" int me032r_choice(){return p.choice;}
extern "C" int me032r_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned cap,unsigned* used){
    if(mode>2 || op>2 || !n || n>4194304 || !count || count>65536 ||
       (cap!=1 && cap!=2 && cap!=4)) return 1;
    if(p.n!=n || p.count!=count || p.mode!=mode || p.op!=op || p.cap!=cap){
        me032r_reset();
        p.n=n;p.count=count;p.mode=mode;p.op=op;p.cap=cap;
        if(n<65536 || count<4 || count>7 || cap!=4 || omp_in_parallel() || omp_get_num_procs()<4)
            p.choice=0;
    }
    auto run=[&](int j){
        return j?me032j_batch(op,n,count,a,b,out,rows,cap,used)
                :prdu_p_batch(PRDU_SPEED,op,n,count,a,b,out,rows,cap,used);
    };
    if(p.choice>=0) return run(p.choice);
    unsigned k=p.step;
    if(k<8){
        int rc=run(k==7);
        if(!rc) ++p.step;
        return rc;
    }
    unsigned pair=(k-8)/2, j=(k&1)^(pair&1);
    auto start=std::chrono::steady_clock::now();
    auto c=std::clock();
    int rc=run(j);
    auto end=std::clock();
    if(rc) return rc;
    if(c==std::clock_t(-1) || end<=c){p.choice=0;return 0;}
    p.wall[j][pair]=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    p.cpu[j][pair]=double(end-c)/CLOCKS_PER_SEC;
    if(++p.step==18) p.choice=choose();
    return 0;
}
