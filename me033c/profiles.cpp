#include "me033c.h"
#include <sched.h>
#include <unistd.h>
#define me033b_clear reset_internal
#define me033b_batch run_internal
#define me033b_hit me033c_hit
#define me033b_bytes me033c_bytes
#include "../me033b/workers.cpp"
namespace {
struct Machine {
    pid_t pid=0;
    cpu_set_t mask{};
    bool same(const Machine& b) const {
        return pid && pid==b.pid && CPU_EQUAL(&mask,&b.mask);
    }
};
struct Slot {Machine host;Tune plan;};
thread_local Slot bank[8];
thread_local Machine active;
thread_local unsigned cursor=0;
thread_local bool restored=false;
bool compatible(const Tune& a,const Tune& b){
 return a.n==b.n && a.rows==b.rows && a.op==b.op && a.profile==b.profile && a.cap==b.cap && a.budget==b.budget;
}
void save(){
 if(!active.pid || !s.n)return;
 Slot* dest=nullptr;
 for(auto& e:bank)if(active.same(e.host) && compatible(e.plan,s)){dest=&e;break;}
 if(!s.ready){
   if(dest)*dest=Slot{};
   return;
 }
 if(!dest)dest=&bank[cursor++%8];
 *dest=Slot{active,s};dest->plan.slow=0;
}
}
extern "C" size_t me033c_metadata(){return sizeof(bank)+sizeof(active)+sizeof(cursor)+sizeof(restored);}
extern "C" int me033c_restored(){return restored;}
extern "C" void me033c_end(){save();reset_internal();active={};restored=false;}
extern "C" void me033c_clear(){reset_internal();active={};restored=false;cursor=0;for(auto& e:bank)e=Slot{};}
extern "C" int me033c_batch(unsigned op,size_t n,size_t rows,const int64_t*x,const int64_t*y,
 int64_t*out,GResult*status,unsigned cap,unsigned*used,size_t limit,unsigned profile){
 restored=false;
 if((cap!=1 && cap!=2 && cap!=4)||profile>1)return 1;
 Machine host{};
 if(!sched_getaffinity(0,sizeof(host.mask),&host.mask))host.pid=getpid();
 Tune key{};key.n=n;key.rows=rows;key.op=op;key.cap=cap;key.profile=profile;key.budget=limit;
 if(!compatible(s,key)||!active.same(host)){
   save();reset_internal();active=host;
   for(const auto& e:bank)if(host.same(e.host)&&compatible(key,e.plan)){
      s=e.plan;restored=true;break;
   }
 }
 return run_internal(op,n,rows,x,y,out,status,cap,used,limit,profile);
}
