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
#include <fstream>
#include "policy.hpp"
int main(int argc,char**argv){
 if(argc==1){test_monitor();return 0;}assert(argc==6);
 size_t n=stoul(argv[1]),l=n/2;
 unsigned seed=stoul(argv[2]);
 string m=argv[3];bool hex=m=="HEXL",ref=m=="REF",online=m=="G";
 int op=stoi(argv[4]),session=stoi(argv[5]);assert(op==1||op==2);
 bool adaptive=m=="I"||m=="K",hybrid=m=="H"||adaptive;
 bool uncertain=n==262144||n==524288,hit=false;
 int cap=4;
 if(hybrid && getenv("H_CPUS"))cap=stoi(getenv("H_CPUS"));
 if(hybrid && getenv("H_BYTES") && stoull(getenv("H_BYTES"))<16*n-8)return 42;
 int t=hex||ref||m=="F1"?1:4;
 auto policy=Clock::now();
 string profile,key;Monitor watch;
 cpu_set_t avail;CPU_ZERO(&avail);assert(!sched_getaffinity(0,sizeof(avail),&avail));
 cap=min(cap,CPU_COUNT(&avail));
 bool economy=adaptive && getenv("I_CPU_FIRST");
 bool memory=adaptive && getenv("I_MEMORY_FIRST");

 if(hybrid){
   if(cap<1)return 43;
   if(cap<4 || n<262144 || economy || memory)t=1;
   else if(adaptive){
     key=identity(n,op,avail,cap);
     profile=m=="K"?"original":"ip-"+to_string(n)+"-"+to_string(op);
     string stored;int k;double avg;
     if((ifstream(profile)>>stored>>k>>avg) && stored==key && (k==1||k==4) && isfinite(avg) && avg>0){
       hit=true;watch.original=watch.choice=k;watch.baseline=avg;t=k;
     }else if(uncertain)online=true;
   }
   else if(uncertain){
     profile="profile-h1-"+to_string(n)+"-"+to_string(op);
     int k=0;
     if(m=="H" && (ifstream(profile)>>k) && (k==1||k==4)){hit=true;t=k;}
     else online=true;
   }
 }
 double policy_us=us(policy);
 cpu_set_t cp,mask;CPU_ZERO(&mask);assert(!sched_getaffinity(0,sizeof(cp),&cp));
 for(int i=0;i<CPU_SETSIZE && CPU_COUNT(&mask)<(adaptive&&hit?4:t);i++)if(CPU_ISSET(i,&cp))CPU_SET(i,&mask);
 assert(CPU_COUNT(&mask)==(adaptive&&hit?4:t));
 assert(!sched_setaffinity(0,sizeof(mask),&mask));
 omp_set_dynamic(0);
 assert(n>=64 && n<=1u<<22 && !(n&(n-1)));
 uint64_t psi=power(3,(P-1)/(2*n));
 unique_ptr<Plan> plan;
#ifdef EXTERNAL
 unique_ptr<intel::hexl::NTT> he;
#endif
 long base=rss();auto start=Clock::now();
 if(hex){
#ifdef EXTERNAL
 he=make_unique<intel::hexl::NTT>(n,P,psi);
#else
 return 2;
#endif
 }else if(!ref){
 force_avx2=!( __builtin_cpu_supports("avx512ifma") && __builtin_cpu_supports("avx512f") ) || getenv("F_AVX2");
 plan=make_unique<Plan>(n,t);
 }
 double prep=us(start);long planned=rss();
 vector<int32_t> u(l),v(l),out(n),expected(n);
 auto ws=Clock::now();
 vector<uint32_t>a,b;vector<uint64_t>x,y;
 if(hex){x.resize(n);y.resize(n);}else{a.resize(n);b.resize(n);}
 double workspace=us(ws);
 auto fillin=[&](auto& A,auto& B,int op){
 #pragma omp parallel for num_threads(t) if(t>1)
 for(size_t i=0;i<l;i++){
 int z=u[op==1?i:l-1-i];A[i]=z<0?P+z:z;B[i]=v[i]<0?P+v[i]:v[i];A[i+l]=B[i+l]=0;
 }};
 auto center=[](uint32_t z){return z>P/2?int(z)-int(P):int(z);};

 double costs[5]={};
 for(int rep=0;rep<8;rep++){
 unsigned input_seed=seed+2000*session+100*rep+10000*op+n;
 mt19937 rng(input_seed);
 for(auto& z:u)z=int(rng()%21)-10;
 for(auto& z:v)z=int(rng()%21)-10;
 string file="ref"+to_string(rep);
 if(ref){
 fillin(a,b,op);transform(a,false);transform(b,false);
 for(size_t j=0;j<n;j++)a[j]=mul(a[j],b[j]);
 transform(a,true);for(size_t j=0;j<n;j++)expected[j]=center(a[j]);
 for(size_t k:{size_t(0),l/3,l-1,l,n-2,n-1}){
 int64_t sum=0;for(size_t j=0;j<l;j++)if(k>=j && k-j<l)sum+=u[op==1?j:l-1-j]*v[k-j];
 assert(sum==expected[k]);}
 ofstream(file,ios::binary).write((char*)expected.data(),4*n);continue;
 }
 ifstream f(file,ios::binary);assert(f.read((char*)expected.data(),4*n));

 double c=cpu();auto tick=Clock::now();
 int event=0;
 if(adaptive && hit)t=watch.next();
 if(online){
   if(rep<4)t=(rep==0||rep==3)?1:4;
   else t=costs[4]<0.97*costs[1]?4:1;
 }
 if(hex){
#ifdef EXTERNAL
 fillin(x,y,op);he->ComputeForward(x.data(),x.data(),1,1);he->ComputeForward(y.data(),y.data(),1,1);
 intel::hexl::EltwiseMultMod(x.data(),x.data(),y.data(),n,P,1);he->ComputeInverse(x.data(),x.data(),1,1);
 for(size_t j=0;j<n;j++)out[j]=center(x[j]);
#endif
 }else{
 fillin(a,b,op);plan->dif(a,t);plan->dif(b,t);
 #pragma omp parallel for num_threads(t) if(t>1)
 for(size_t j=0;j<n;j+=4096)if(force_avx2)products8(a.data()+j,b.data()+j,a.data()+j,min(size_t(4096),n-j));else h512::products_ifma(a.data()+j,b.data()+j,min(size_t(4096),n-j));
 plan->dit(a,t);

 uint32_t w=plan->inv_n;
 auto ww=_mm256_set1_epi32(w),q=_mm256_set1_epi32(uint32_t((uint64_t(w)<<32)/P));
 // Reverse the whole vector in registers and rotate destinations by one.
 #pragma omp parallel for num_threads(t) if(t>1)
 for(size_t j=0;j<n;j+=8){
 auto z=mulv(ld(a.data()+j),ww,q);
 z=_mm256_sub_epi32(z,_mm256_and_si256(_mm256_cmpgt_epi32(z,_mm256_set1_epi32(P/2)),_mm256_set1_epi32(P)));
 if(j)_mm256_storeu_si256((__m256i*)(out.data()+n-j-7),reverse8(z));
 else{int32_t tmp[8];_mm256_storeu_si256((__m256i*)tmp,z);out[0]=tmp[0];for(int k=1;k<8;k++)out[n-k]=tmp[k];}
 }
 }
 if(online && rep<4)costs[t]+=us(tick);
 if(online && rep==3 && m=="H"){
   string tmp=profile+".tmp";
   ofstream outp(tmp);
   outp<<(costs[4]<0.97*costs[1]?4:1);
   outp.close();assert(outp && !rename(tmp.c_str(),profile.c_str()));
 }
 if(m=="I" && !economy && !memory && cap==4 && n>=262144){
   double dt=us(tick);
   if(hit){
      event=watch.observe(dt,rep);
      if(event>=2)save_profile(profile,key,watch.choice,watch.baseline);
   }else if(rep>=4){
      costs[0]+=dt;
      if(rep==7)save_profile(profile,key,t,costs[0]/4);
   }
 }
 double elapsed=us(tick);c=cpu()-c;
 size_t errors=0;for(size_t j=0;j<n;j++)errors+=expected[j]!=out[j];
 cout<<fixed<<setprecision(3)<<"DATA "<<m<<','<<n<<','<<op<<','<<rep<<','<<t<<','<<input_seed<<','<<psi<<','<<workspace<<','<<prep<<','<<elapsed<<','<<c<<','<<base<<','<<planned<<','<<rss()<<','<<errors<<','<<n<<','<<session<<','<<hit<<','<<policy_us<<','<<event<<'\n';
 if(errors)return 1;
 }
 }
