#include <cstdint>
#include <cstdlib>
#include <iostream>
constexpr int choose(uint64_t n,uint64_t bytes){
 if(n<8192||n>(1u<<23)||(n&(n-1)))return 0;
 return bytes>=14*n-8?14:bytes>=12*n-8?12:bytes>=10*n-4?10:0;
}
int main(int argc,char**argv){
 if(argc!=3)return 1;
 auto n=strtoull(argv[1],nullptr,10),b=strtoull(argv[2],nullptr,10);
 int c=choose(n,b);if(!c)return 2;
 std::cout<<c<<"\n";
}
