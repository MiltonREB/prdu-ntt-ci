#include <chrono>
#include <iostream>
#include <fstream>
#include <iomanip>
#include <cassert>
#include <sched.h>
#include <sys/resource.h>
#include "rivals.cpp"
using Clock=chrono::steady_clock;
double us(Clock::time_point start){return chrono::duration<double,micro>(Clock::now()-start).count();}
double cpu(){timespec t;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t);return t.tv_sec*1e6+t.tv_nsec/1e3;}
long rss(){rusage r;getrusage(RUSAGE_SELF,&r);return r.ru_maxrss;}
int main(int argc,char**argv){
 assert(argc==6);
 int n=stoi(argv[1]),seed=stoi(argv[2]),op=stoi(argv[4]),session=stoi(argv[5]);
 string m=argv[3];int t=m=="FFT4"?4:1,id=m=="ACL"?0:m=="FLINT"?3:2;
 cpu_set_t cp,mask;CPU_ZERO(&mask);assert(!sched_getaffinity(0,sizeof(cp),&cp));
 for(int i=0;i<CPU_SETSIZE&&CPU_COUNT(&mask)<t;i++)if(CPU_ISSET(i,&cp))CPU_SET(i,&mask);
 assert(CPU_COUNT(&mask)==t && !sched_setaffinity(0,sizeof(mask),&mask));
 long base=rss();auto start=Clock::now();
#ifdef EXTERNAL
 if(id==2 && t==4){assert(fftw_init_threads());fftw_plan_with_nthreads(t);}
#else
 assert(id==0);
#endif
 Plan p(id,n/2);double prep=us(start);long planned=rss();
 vector<int32_t> in(n),ref(n),out(n);
 for(int rep=0;rep<8;++rep){
   ifstream f("in"+to_string(rep),ios::binary),r("ref"+to_string(rep),ios::binary);
   assert(f.read((char*)in.data(),4*n)&&r.read((char*)ref.data(),4*n));
   double c=cpu();auto tick=Clock::now();
   p.run(in.data(),in.data()+n/2,out.data(),op==2);
   double elapsed=us(tick);c=cpu()-c;
   int errors=0;for(int j=0;j<n-1;j++)errors+=out[j]!=ref[j];
   cout<<fixed<<setprecision(3)<<"DATA "<<m<<','<<n<<','<<op<<','<<rep<<','<<t<<','<<seed+2000*session+100*rep+10000*op+n<<",,0,"<<prep<<','<<elapsed<<','<<c<<','<<base<<','<<planned<<','<<rss()<<','<<errors<<','<<n-1<<','<<session<<",0,0,0\n";
   if(errors)return 1;
 }
}
