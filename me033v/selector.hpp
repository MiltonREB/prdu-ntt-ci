#pragma once
#include "u.hpp"
#include <string_view>
namespace me033v {
constexpr int limit(size_t n, std::string_view model){
 if(n>=(1u<<20) && n<=(1u<<23)){
   if(model.find("AMD EPYC 7763 ")!=model.npos)return 2;
   if(model.find("AMD EPYC 9V45 ")!=model.npos && n<=(1u<<21))return 2;
 }
 return 4;
}
static_assert(limit(1<<23,"AMD EPYC 7763 64-Core Processor")==2);
static_assert(limit(1<<21,"AMD EPYC 9V45 96-Core Processor")==2);
static_assert(limit(1<<22,"AMD EPYC 9V45 96-Core Processor")==4);
static_assert(limit(1<<20,"Intel(R) Xeon(R) 6975P-C")==4);
static_assert(limit(1<<23,"unknown")==4);
}
