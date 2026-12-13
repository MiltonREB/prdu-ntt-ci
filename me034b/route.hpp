#pragma once
#include <cstdint>
#include <string_view>
namespace me034b {
enum class Priority { latency, memory, cpu };
struct Route { int format, workers; uint64_t bytes; bool calibrate; };
constexpr bool contains_ci(std::string_view s,std::string_view lower){
 for(size_t i=0;i+lower.size()<=s.size();++i){
  size_t k=0;
  for(;k<lower.size();++k){
   char c=s[i+k];
   if(c>='A'&&c<='Z')c+=32;
   if(c!=lower[k])break;
  }
  if(k==lower.size())return true;
 }
 return false;
}
constexpr Route choose(uint64_t n,int cap,uint64_t available,Priority goal,std::string_view model){
 if(n<8192||n>(1u<<23)||(n&(n-1))||cap<1||available<10*n-4)return {};
 int limit=cap<2||goal==Priority::cpu||n<32768?1:cap<4?2:4;
 int f=14;
 if(goal==Priority::memory)f=10;
 else if(n>=1048576 && model.find("EPYC 7763")!=model.npos)f=10;
 else if(n>=1048576 && !contains_ci(model,"intel"))f=12;
 if(f==14 && available<14*n-8)f=12;
 if(f==12 && available<12*n-8)f=10;
 return {f,limit,n*f-(f==10?4:8),limit==4};
}
}
