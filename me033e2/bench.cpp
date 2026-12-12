#include <chrono>
#include <iostream>
#include <iomanip>
#include <numeric>
#include <random>
#include <string>
#include <cassert>
#include <sys/resource.h>
#include <sched.h>
#include <time.h>
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#endif
#include "n0921e.inc"
using namespace std;
using Clock=chrono::steady_clock;
double us(Clock::time_point t){return chrono::duration<double,micro>(Clock::now()-t).count();}
double cpu(){timespec t;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t);return 1e6*t.tv_sec+t.tv_nsec/1e3;}
long rss(){rusage s;getrusage(RUSAGE_SELF,&s);return s.ru_maxrss;}
template<class T> void reverse_bits(vector<T>& a){
 for(size_t i=1,j=0;i<a.size();i++){
   size_t b=a.size()/2;for(;j&b;b/=2)j^=b;j^=b;
   if(i<j)swap(a[i],a[j]);
 }
}
vector<uint32_t> reference(int op,vector<uint32_t> a,const vector<uint32_t>& b,uint32_t psi){
 size_t n=a.size();
 if(op==2){for(size_t j=0;j<n;++j)a[j]=uint64_t(a[j])*b[j]%P;}
 else if(op==0){
   uint32_t w=1;
   for(auto& v:a){v=mul(v,w);w=mul(w,psi);}
   transform(a,false);reverse_bits(a);
 }else{
   reverse_bits(a);transform(a,true);
   uint32_t w=1,inv=power(psi,P-2);
   for(auto& v:a){v=mul(v,w);w=mul(w,inv);}
 }
 return a;
}
int main(int argc,char**argv){
 assert(argc==4);
 const size_t n=stoul(argv[1]);const unsigned seed=stoul(argv[2]);
 bool hex=string(argv[3])=="HEXL";
 bool separate=string(argv[3])=="INV512";
 bool wide=!hex;
 if(wide && (!__builtin_cpu_supports("avx512f") || !__builtin_cpu_supports("avx512ifma")))return 0;
 force_avx2=!wide;
 cpu_set_t cp;CPU_ZERO(&cp);assert(!sched_getaffinity(0,sizeof(cp),&cp));
 int core=0;while(core<CPU_SETSIZE && !CPU_ISSET(core,&cp))core++;
 assert(core<CPU_SETSIZE);CPU_ZERO(&cp);CPU_SET(core,&cp);assert(!sched_setaffinity(0,sizeof(cp),&cp));
 assert(n>=64 && n<=(1u<<22) && !(n&(n-1)) && (P-1)%(2*n)==0);
 const uint64_t psi=power(3,(P-1)/(2*n));assert(power(psi,n)==P-1);
 vector<uint32_t> a,b,twi,unt;
 vector<uint64_t> x,y;
 unique_ptr<Plan> plan,inverse;
#ifdef EXTERNAL
 unique_ptr<intel::hexl::NTT> he;
#endif
 long baseline=rss();
 auto start=Clock::now();
 if(hex){
#ifdef EXTERNAL
   he=make_unique<intel::hexl::NTT>(uint64_t(n),uint64_t(P),uint64_t(psi));
#else
   return 2;
#endif
 }else{
   plan=make_unique<Plan>(n,1);
   if(separate)inverse=make_unique<Plan>(n,1,true);
   twi.resize(n);unt.resize(n);
   uint32_t inv=power(psi,P-2);twi[0]=1;unt[0]=plan->inv_n;
   for(size_t j=1;j<n;j++){twi[j]=mul(twi[j-1],psi);unt[j]=mul(unt[j-1],inv);}
 }
 double prep=us(start);long planned=rss();
 if(hex){x.resize(n);y.resize(n);}else{a.resize(n);b.resize(n);}
 auto multiply=[&](const uint32_t* v){
    if(wide)h512::products_ifma(a.data(),v,n);
    else products8(a.data(),v,a.data(),n);
 };
 vector<uint32_t> in(n),rhs(n);mt19937 gen(seed+n);
 for(auto& v:in)v=gen()%P;
 for(auto& v:rhs)v=gen()%P;
 in[0]=0;in[1]=P-1;rhs[1]=P-1;in[n-1]=P-1;
 for(int op=1;op<=1;op++){
    auto ref=reference(op,in,rhs,psi);
    if(hex)copy(rhs.begin(),rhs.end(),y.begin());else b=rhs;
    for(int rep=0;rep<10;rep++){
       if(hex)copy(in.begin(),in.end(),x.begin());else a=in;
       double c=cpu();auto t=Clock::now();
       if(hex){
#ifdef EXTERNAL
          if(op==0)he->ComputeForward(x.data(),x.data(),1,1);
          if(op==1)he->ComputeInverse(x.data(),x.data(),1,1);
          if(op==2)intel::hexl::EltwiseMultMod(x.data(),x.data(),y.data(),n,P,1);
#endif
       }else{
          if(op==0){multiply(twi.data());plan->dif(a,1);}
          if(op==1){if(separate)inverse->dit(a,1);else{plan->dit(a,1);reverse(a.begin()+1,a.end());}multiply(unt.data());}
          if(op==2)multiply(b.data());
       }
       double elapsed=us(t);c=cpu()-c;
       size_t errors=0;
       for(size_t j=0;j<n;++j)errors+=ref[j]!=(hex?x[j]:a[j]);
       cout<<fixed<<setprecision(3)<<"DATA "<<argv[3]<<','<<n<<','<<op<<','<<rep<<','<<core<<','<<seed<<','<<psi<<','<<prep<<','<<elapsed<<','<<c<<','<<baseline<<','<<planned<<','<<rss()<<','<<errors<<','<<n<<'\n';
       if(errors){cerr<<"mismatch "<<argv[3]<<" op "<<op<<" n "<<n<<" count "<<errors<<endl;return 1;}
    }
 }
}
