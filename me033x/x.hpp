#pragma once
#include <cstddef>
namespace me033x {
struct Plan {
 int team, trials;
 bool lean;
 size_t bytes;
 constexpr int probe(int rep,int phase) const {
   return trials==3?1<<((rep+phase)%3):trials==2?2<<((rep+phase)%2):team;
 }
 int finish(const double* scores) const {
   if(!trials)return team;
   int best=trials==3?1:2;
   for(int h=best*2;h<=4;h*=2)if(scores[h]<0.97*scores[best])best=h;
   return best;
 }
};
constexpr Plan select(size_t n,int cap,size_t budget){
 if(cap<1||n<8192||n>(1u<<23)||(n&(n-1))||budget<12*n-8)return {};
 bool lean=budget<14*n-8;
 int team=cap<2||n<32768?1:cap<4?2:4;
 return {team,team<4?0:(n<1048576?3:2),lean,(lean?12:14)*n-8};
}
static_assert(!select(8192,4,12*8192-9).team);
static_assert(select(8192,4,12*8192-8).team==1);
static_assert(select(65536,4,14*65536-8).trials==3);
static_assert(select(1<<23,3,96<<20).team==2);
static_assert(select(1<<23,4,96<<20).lean);
static_assert(!select(1<<22,4,96<<20).lean);
}
