#include "me033b.h"
#include <algorithm>
#include <chrono>
#include <time.h>
namespace {
struct Tune {
 size_t n=0, rows=0, budget=0;
 unsigned op=0,cap=0,profile=0,step=0,choice=0,slow=0;
 double elapsed[5]={},cpu[5]={};
 bool ready=false;
 unsigned next() const {
    if(ready)return choice;
    if(!step || cap==1)return cap;
    static constexpr unsigned four[]={4,2,1,1,2,4},two[]={2,1,1,2};
    return cap==4?four[step-1]:two[step-1];
 }
 void record(unsigned w,double t,double c){
    if(cap==1)return;
    if(ready){
       slow=t>1.50*elapsed[w]/2 ? slow+1:0;
       if(slow==3){
           step=1;ready=false;slow=0;
           std::fill_n(elapsed,5,0.0);std::fill_n(cpu,5,0.0);
       }
       return;
    }
    if(step++==0)return;
    elapsed[w]+=t;cpu[w]+=c;
    if(step!=(cap==4?7u:5u))return;
    choice=cap;
    for(unsigned i=1;i<=cap;i*=2)if(elapsed[i]<elapsed[choice])choice=i;
    double bound=elapsed[choice]*1.35;
    if(profile==B_ECONOMY)
        for(unsigned i=1;i<=cap;i*=2)
            if(elapsed[i]<=bound && cpu[i]<cpu[choice])choice=i;
    ready=true;
 }
};
thread_local Tune s;
double process_ns(){
 timespec t{};
 if(clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t))return 0;
 return 1e9*t.tv_sec+t.tv_nsec;
}
}
extern "C" int me033b_hit(){return me033a_hit();}
extern "C" size_t me033b_bytes(){return me033a_bytes();}
extern "C" void me033b_clear(){s=Tune{};me033a_clear();}
extern "C" int me033b_batch(unsigned op,size_t n,size_t rows,const int64_t*x,const int64_t*y,
 int64_t*out,GResult*status,unsigned cap,unsigned*used,size_t limit,unsigned profile){
 if((cap!=1 && cap!=2 && cap!=4) || profile>1)return 1;
 if(s.n!=n || s.rows!=rows || s.op!=op || s.cap!=cap || s.profile!=profile || s.budget!=limit){
    s=Tune{};s.n=n;s.rows=rows;s.op=op;s.cap=cap;s.profile=profile;s.budget=limit;
 }
 unsigned w=s.next();
 auto start=std::chrono::steady_clock::now();
 double c=process_ns();
 int rc=me033a_batch(op,n,rows,x,y,out,status,w,used,limit);
 if(!rc){
    double cpu=process_ns()-c;
    double t=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count();
    s.record(w,t,cpu);
 }
 return rc;
}
