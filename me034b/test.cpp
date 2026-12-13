#include "route.hpp"
#include <cassert>
#include <iostream>
using namespace me034b;
int main(){
 int cases=0;
 for(uint64_t n=8192;n<=8388608;n*=2)
 for(uint64_t available:{10*n-5,10*n-4,12*n-9,12*n-8,14*n-9,14*n-8})
 for(int cap=0;cap<=6;cap++)
 for(auto goal:{Priority::latency,Priority::cpu,Priority::memory})
 for(std::string_view cpu:{"AMD EPYC 7763","Intel(R) Xeon(R)","AMD EPYC 9V45","unseen","INTEL(R) XEON(R) PLATINUM 8573C","intel","iNtEl"}){
  auto r=choose(n,cap,available,goal,cpu);
  if(cap==0||available<10*n-4)assert(!r.format&&!r.workers&&!r.bytes);
  else{
   int want=goal==Priority::memory||available<12*n-8?10:
     (n>=1048576&&cpu=="AMD EPYC 7763")?10:
     (n>=1048576&&(cpu=="AMD EPYC 9V45"||cpu=="unseen"))||available<14*n-8?12:14;
   assert(r.format==want&&r.bytes<=available);
   assert(r.bytes==n*want-(want==10?4:8));
   assert(r.workers==(goal==Priority::cpu||cap==1||n<32768?1:cap<4?2:4));
   assert(r.calibrate==(r.workers==4));
  }
  ++cases;
 }
 for(int n:{0,1,8191,8193,8388609,16777216})assert(!choose(n,4,UINT64_MAX,Priority::latency,"unknown").format);
 std::cout<<cases<<" combinations and 6 invalid lengths OK\n";
}
