#include <bits/stdc++.h>
#include <omp.h>
#include "n0921e.inc"
using namespace std;
#include "kernel.hpp"
namespace {
struct Work{
 size_t n;int t;bool lean;
 unique_ptr<Plan> p;
 vector<uint32_t>a,b;
 Work(size_t size,int kind):n(size),t(kind==2?2:4),lean(kind>=12&&kind!=14){
#ifdef TEN
  force_avx2=true;assert(kind==10);lean=true;
#else
  force_avx2=!(__builtin_cpu_supports("avx512ifma")&&__builtin_cpu_supports("avx512f"));assert(kind!=10);
#endif
  p=make_unique<Plan>(n/2,t,false,!lean);
  if(lean)p->oddW=power(3,(P-1)/n);
  p->n=n;p->inv_n=power(n,P-2);
 }
};
}
#ifdef TEN
#define FN(x) ten_##x
#else
#define FN(x) full_##x
#endif
extern "C" void* FN(create)(size_t n,int kind){return new Work(n,kind);}
extern "C" void FN(drop)(void* ptr){delete static_cast<Work*>(ptr);}
extern "C" void FN(allocate)(void* ptr){
 auto& w=*static_cast<Work*>(ptr);w.a.resize(w.n);w.b.resize(w.n);
}
extern "C" void FN(release)(void* ptr){
 auto& w=*static_cast<Work*>(ptr);vector<uint32_t>().swap(w.a);vector<uint32_t>().swap(w.b);
}
extern "C" int32_t* FN(run)(void* ptr,const int32_t*u,const int32_t*v,bool corr,size_t l){
 auto& w=*static_cast<Work*>(ptr);
 int32_t* out=reinterpret_cast<int32_t*>(w.b.data());
 if(w.lean)linear_k<false,true>(*w.p,w.a.data(),w.b.data(),u,v,out,corr,4,l,16384);
 else if(w.t==2)linear_k<true>(*w.p,w.a.data(),w.b.data(),u,v,out,corr,2,l,16384);
 else linear_k(*w.p,w.a.data(),w.b.data(),u,v,out,corr,4,l,16384);
 return out;
}
