#pragma once
#include "base.hpp"
namespace me033u {
using me033t::Storage;
using me033r::Goal;
struct Pick {me033r::Decision team; Storage storage; size_t bytes;};
// Count the two working vectors, roots and quotients, and any separate result.
constexpr Pick choose(size_t n,int cap,Goal goal,size_t budget,bool amd){
 if(cap<1 || n<8192 || n>(1u<<23) || (n&(n-1)) || budget<14*n-8)
    return {{0,0,false},Storage::compact,0};
 auto team=me033r::choose(n,cap,goal);
 if(team.workers==4 && amd && n==(1u<<23) && budget>=20*n-8)
    return {team,Storage::separate,20*n-8};
 if(team.workers==4 && budget>=16*n-8)
    return {team,Storage::reuse,16*n-8};
 return {team,Storage::compact,14*n-8};
}
constexpr size_t N=1u<<23;
static_assert(!choose(N,4,Goal::latency,14*N-9,true).team.workers);
static_assert(!choose(N,0,Goal::cpu,20*N,false).team.workers);
static_assert(!choose(N-1,4,Goal::latency,20*N,false).team.workers);
static_assert(choose(N,4,Goal::latency,20*N-8,true).storage==Storage::separate);
static_assert(choose(N,4,Goal::latency,20*N-9,true).storage==Storage::reuse);
static_assert(choose(N,4,Goal::latency,20*N,false).storage==Storage::reuse);
static_assert(choose(N,4,Goal::latency,16*N-9,false).storage==Storage::compact);
static_assert(choose(N,3,Goal::latency,14*N-8,true).team.workers==2);
static_assert(choose(N,4,Goal::balanced,20*N,true).team.workers==2);
static_assert(choose(N,4,Goal::cpu,20*N,true).team.workers==1);
}
