#include <bits/stdc++.h>
#include <omp.h>
#include <atcoder/convolution>
#include <sys/resource.h>
#include "overlap_ntt.inc"

using namespace std;
using Clock=chrono::steady_clock;
double us(Clock::time_point start){return chrono::duration<double,micro>(Clock::now()-start).count();}
double cpu(){timespec ts;clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&ts);return 1e6*ts.tv_sec+ts.tv_nsec/1000.;}
#define DECL(x) extern "C" {void* x##_create(size_t,int);void x##_drop(void*);void x##_allocate(void*);void x##_release(void*);int32_t* x##_run(void*,const int32_t*,const int32_t*,bool,size_t);}
DECL(ten)
DECL(full)
struct Engine{
 int kind=0;void* ptr=nullptr;bool ready=false;
 Engine()=default;Engine(const Engine&)=delete;
 void clear(){if(ptr)(kind==10?ten_drop:full_drop)(ptr);ptr=nullptr;ready=false;}
 ~Engine(){clear();}
};
int main(int argc,char**argv){
 assert(argc==8||argc==10);size_t n=stoul(argv[1]),l=stoul(argv[2]);int op=stoi(argv[3]);unsigned seed=stoul(argv[4]);
 assert(l>n/4&&l<=n/2&&100*l<P/2&&(op==1||op==2));
 omp_set_dynamic(0);
 string arm=argv[5];int kind=stoi(argv[6]),slot=stoi(argv[7]);
 bool ref=arm=="ref";
 auto decision=Clock::now();
 string policy=arm=="I"?(n==1048576?"P":"R"):arm;
 if(arm=="J"||arm=="C"){
  bool intel=string(getenv("CPU_LABEL")).find("Intel")!=string::npos||string(getenv("CPU_LABEL")).find("INTEL")!=string::npos;
  kind=arm=="C"?1:(n==8388608?12:14);
  policy=intel?"F":(n==8388608?"R":"P");
 }
 double choose=us(decision);
 assert(ref||policy=="R"||policy=="F"||policy=="P"||policy=="A");
 assert(kind==1||kind==12||kind==14||kind==10);
 fstream file("answers.bin",ios::binary|(ref?ios::out:ios::in));
 assert(file);
 vector<int32_t>u(l),v(l),out(2*l-1),oracle(n);
 vector<uint32_t>a(ref?n:0),b(ref?n:0);
 unsigned input=0;
 auto generate=[&](int batch,int rep){
  input=seed+n+op*100000+((batch-2)%2+2)*1000+rep*10;mt19937 gen(input);
  for(auto& x:u)x=int(gen()%21)-10;
  for(auto& x:v)x=int(gen()%21)-10;
  if(!ref){
   if(rep==0&&batch%2==0)file.seekg(0);
   assert(file.read((char*)oracle.data(),4*n));
   return;
  }
  fill(a.begin(),a.end(),0);fill(b.begin(),b.end(),0);
  for(size_t j=0;j<l;j++){
   int x=u[op==1?j:l-1-j],y=v[j];a[j]=x<0?x+P:x;b[j]=y<0?y+P:y;
  }
  transform(a,false);transform(b,false);for(size_t j=0;j<n;j++)a[j]=mul(a[j],b[j]);
  transform(a,true);
  for(size_t j=0;j<n;j++)oracle[j]=a[j]>P/2?int(a[j])-int(P):int(a[j]);
  ofstream inputfile("input"+to_string(batch*8+rep),ios::binary);
  assert(inputfile.write((char*)u.data(),4*l).write((char*)v.data(),4*l));
  assert(file.write((char*)oracle.data(),4*n));
  for(size_t k:{size_t(0),l/3,l-1,l,2*l-2,2*l-1}){
   int64_t sum=0;for(size_t j=0;j<l;j++)if(k>=j&&k-j<l)sum+=u[op==1?j:l-1-j]*v[k-j];
   assert(sum==oracle[k]);
  }
 };
 Engine state;
 auto call=[&](Engine& w,int kind,string arm,int batch,int rep,int order){
  double cpu0=cpu();auto start=Clock::now();
  bool make=!w.ptr&&arm!="A",alloc=!w.ready&&arm!="A";
  if(make){w.kind=kind;w.ptr=(kind==10?ten_create:full_create)(n,kind);}
  assert(arm=="A"||w.kind==kind);
  auto t1=Clock::now();
  if(alloc){(kind==10?ten_allocate:full_allocate)(w.ptr);w.ready=true;}
  auto t2=Clock::now();
  int32_t* result=out.data();
  if(arm=="A"){
   auto x=u;
   if(op==2)reverse(x.begin(),x.end());
   auto z=atcoder::convolution<998244353>(x,v);
   assert(z.size()==out.size());
   for(size_t j=0;j<z.size();j++)out[j]=z[j]>int(P/2)?z[j]-int(P):z[j];
  }else result=(kind==10?ten_run:full_run)(w.ptr,u.data(),v.data(),op==2,l);
  auto t3=Clock::now();
  if(arm!="A")memcpy(out.data(),result,out.size()*sizeof(int32_t));
  double wall=us(start),c=cpu()-cpu0;
  size_t errors=0;
  for(size_t i=0;i<out.size();i++)errors+=out[i]!=oracle[i];
  if(arm!="A")for(size_t i=out.size();i<n;i++)errors+=result[i]!=0;
  assert(!errors);
  auto release=Clock::now();
  if((batch==0&&rep==1)||rep==7){
   if(policy=="R")w.clear();
   if(policy=="P"){(kind==10?ten_release:full_release)(w.ptr);w.ready=false;}
  }

  double cleanup=us(release);
  auto diff=[](auto x,auto y){return chrono::duration<double,micro>(x-y).count();};
  cout<<n<<','<<op<<','<<batch<<','<<rep<<','<<order<<','<<arm<<','<<kind<<','<<input<<','<<make<<','<<alloc<<','<<diff(t1,start)<<','<<diff(t2,t1)<<','<<diff(t3,t2)<<','<<wall-diff(t3,start)<<','<<wall<<','<<c<<','<<cleanup<<','<<(arm=="A"?out.size():n)<<','<<errors<<','<<policy<<','<<((arm=="I"||arm=="J"||arm=="C")&&batch==2&&rep==0?choose:0)<<'\n';
  return wall;
 };
 cout<<fixed<<setprecision(4);
 for(int batch=2;batch<=(ref?3:17);batch++)for(int i=0;i<8;i++){
  generate(batch,i);
  if(!ref)call(state,kind,arm,batch,i,slot);
 }
 if(ref){file.close();assert(file);return 0;}
 rusage r;assert(getrusage(RUSAGE_SELF,&r)==0);
 cerr<<"RSS "<<n<<" "<<op<<" "<<kind<<" "<<slot<<" "<<arm<<" "<<r.ru_maxrss<<endl;
}
