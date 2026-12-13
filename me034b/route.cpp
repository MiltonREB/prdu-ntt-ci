#include "route.hpp"
#include <iostream>
#include <charconv>
using namespace me034b;
int main(int argc,char**argv){
 if(argc!=6)return 1;
 auto parse=[](std::string_view s,auto& v){
   auto end=s.data()+s.size();auto a=std::from_chars(s.data(),end,v);
   return a.ec==std::errc()&&a.ptr==end;
 };
 uint64_t n,b;int cap;
 if(!parse(argv[1],n)||!parse(argv[2],cap)||!parse(argv[3],b))return 1;
 std::string_view mode=argv[4];
 if(mode!="A"&&mode!="MEM"&&mode!="CPU")return 1;
 auto r=choose(n,cap,b,mode=="A"?Priority::latency:mode=="CPU"?Priority::cpu:Priority::memory,argv[5]);
 if(!r.format)return 2;
 std::cout<<r.format<<" "<<r.workers<<"\n";
}
