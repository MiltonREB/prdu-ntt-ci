#include <cpuid.h>
#include <cmath>
#include <sstream>
struct Monitor {
 int original=1,choice=1,slow=0,trial=0;
 double baseline=0,recent=0,alternate=0;
 bool done=false;
 int next()const{return trial?5-original:choice;}
 int observe(double elapsed,int rep){
   if(done)return 0;
   if(trial){
     alternate+=elapsed;
     if(++trial==3){
       done=true;trial=0;
       if(alternate<0.95*recent){choice=5-original;baseline=alternate/2;return 3;}
       baseline=recent/2;return 2;
     }
   }else if(rep<=3){
     if(elapsed>baseline*1.15){
       recent+=elapsed;
       if(++slow==2){trial=1;return 1;}
     }else{recent=0;slow=0;}
   }
   return 0;
 }
};
static string identity(size_t n,int op,const cpu_set_t& cp,int cap){
 unsigned a,b,c,d;__cpuid(1,a,b,c,d);
 ostringstream s;s<<"i1-"<<n<<"-"<<op<<"-"<<cap<<"-"<<a<<"-"<<c<<"-"<<bool(__builtin_cpu_supports("avx512ifma"))<<"-"<<bool(getenv("F_AVX2"));
 unsigned maxleaf=__get_cpuid_max(0x80000000,nullptr);
 if(maxleaf>=0x80000004)for(unsigned i=0x80000002;i<=0x80000004;i++){__cpuid(i,a,b,c,d);s<<"-"<<a<<"-"<<b<<"-"<<c<<"-"<<d;}
 for(int i=0;i<CPU_SETSIZE;i++)if(CPU_ISSET(i,&cp))s<<"."<<i;
 return s.str();
}
static void save_profile(const string& file,const string& key,int threads,double avg){
 string tmp=file+".tmp";ofstream stream(tmp);
 stream<<key<<" "<<threads<<" "<<setprecision(16)<<avg<<"\n";
 stream.close();assert(stream && !rename(tmp.c_str(),file.c_str()));
}
static void test_monitor(){
 Monitor m{1,1,0,0,100};assert(!m.observe(120,0));assert(!m.observe(99,1));
 assert(!m.observe(120,2));assert(m.observe(120,3)==1 && m.next()==4);
 assert(!m.observe(100,4));assert(m.observe(100,5)==3 && m.next()==4);
 Monitor x{4,4,0,0,100};x.observe(125,0);assert(x.observe(125,1)==1 && x.next()==1);
 x.observe(122,2);assert(x.observe(122,3)==2 && x.next()==4);
}
