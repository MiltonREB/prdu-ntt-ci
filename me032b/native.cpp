#include <dlfcn.h>
#include <cstdint>
#include <chrono>
#include <vector>
#include <random>
#include <cassert>
#include <cstdio>
#include <algorithm>
extern "C" int oracle(const uint8_t*,uint32_t*,int);
int main(){
 using clock=std::chrono::steady_clock;
 constexpr unsigned n=2097154;
 void* handles[2]={};
 void* plans[2]={};
 using Execute=int(*)(const void*,const uint8_t*,int,uint32_t*,int);
 Execute run[2]={};
 using Check=int(*)(const void*);
 Check check[2]={};
 puts("mode,round,ms");
 for(int j=0;j<2;j++){
    auto h=handles[j]=dlopen(j?"./deps/build/J.so":"./deps/build/A.so",RTLD_NOW|RTLD_LOCAL);
    assert(h);
    auto create=(void*(*)(int,int))dlsym(h,"n093_plan_create_threads");
    run[j]=(Execute)dlsym(h,"n093_execute");
    check[j]=(Check)dlsym(h,"n093_table_check");
    assert(create&&check[j]&&run[j]);
    plans[j]=create(n,1);
    assert(plans[j]&&!check[j](plans[j]));
 }
 std::vector<uint8_t> x(n);
 for(unsigned i=0;i<n;i++)x[i]=i%2;
 std::mt19937 g(32002);
 std::vector<uint32_t> ref(2*n-1),out(ref.size());
 for(int k=0;k<8;k++){
    if(k)std::shuffle(x.begin(),x.end(),g);
    auto saved=x;
    assert(!oracle(x.data(),ref.data(),n)&&x==saved);
    for(int j:{k%2,1-k%2}){
      std::fill(out.begin(),out.end(),UINT32_MAX);
      auto start=clock::now();
      int rc=run[j](plans[j],x.data(),n,out.data(),1);
      double ms=std::chrono::duration<double,std::milli>(clock::now()-start).count();
      assert(!rc&&out==ref&&x==saved);
      printf("%c,%d,%.5f\n",j?'J':'A',k,ms);fflush(stdout);
    }
 }
 for(int j=0;j<2;j++){
    auto destroy=(void(*)(void*))dlsym(handles[j],"n093_plan_destroy");
    assert(destroy&&!check[j](plans[j]));
    destroy(plans[j]);
 }
}
