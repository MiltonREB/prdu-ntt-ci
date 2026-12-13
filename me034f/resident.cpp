#include <bits/stdc++.h>
#include <omp.h>
#include <sys/resource.h>
#include "overlap_ntt.inc"
#include "short.hpp"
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
 assert(argc==5);size_t n=stoul(argv[1]),l=stoul(argv[2]);int op=stoi(argv[3]);unsigned seed=stoul(argv[4]);
 assert(l>n/4&&l<=n/2&&100*l<P/2&&(op==1||op==2));
 omp_set_dynamic(0);
 auto pair=shortlist(n,getenv("CPU_LABEL"));
 map<string,int> codes={{"RMEM2",2},{"W12",12},{"U14",14},{"Z10",10}};
 if((seed+op)%2)swap(pair[0],pair[1]);
 vector<int32_t>u(l),v(l),out(2*l-1),oracle(n);
 vector<uint32_t>a(n),b(n);
 unsigned input=0;
 auto generate=[&](int batch,int rep){
  input=seed+n+op*10000+batch*1000+rep*10;mt19937 gen(input);
  for(auto& x:u)x=int(gen()%21)-10;
  for(auto& x:v)x=int(gen()%21)-10;
  fill(a.begin(),a.end(),0);fill(b.begin(),b.end(),0);
  for(size_t j=0;j<l;j++){
   int x=u[op==1?j:l-1-j],y=v[j];a[j]=x<0?x+P:x;b[j]=y<0?y+P:y;
  }
  transform(a,false);transform(b,false);for(size_t j=0;j<n;j++)a[j]=mul(a[j],b[j]);
  transform(a,true);
  for(size_t j=0;j<n;j++)oracle[j]=a[j]>P/2?int(a[j])-int(P):int(a[j]);
  for(size_t k:{size_t(0),l/3,l-1,l,2*l-2,2*l-1}){
   int64_t sum=0;for(size_t j=0;j<l;j++)if(k>=j&&k-j<l)sum+=u[op==1?j:l-1-j]*v[k-j];
   assert(sum==oracle[k]);
  }
 };
 Engine probes[2],fresh,plan;
 Engine* chosen=nullptr;
 auto call=[&](Engine& w,int kind,string arm,int batch,int rep,int order){
  double cpu0=cpu();auto start=Clock::now();
  bool make=!w.ptr,alloc=!w.ready;
  if(make){w.kind=kind;w.ptr=(kind==10?ten_create:full_create)(n,kind);}
  assert(w.kind==kind);
  auto t1=Clock::now();
  if(alloc){(kind==10?ten_allocate:full_allocate)(w.ptr);w.ready=true;}
  auto t2=Clock::now();
  auto result=(kind==10?ten_run:full_run)(w.ptr,u.data(),v.data(),op==2,l);
  auto t3=Clock::now();
  memcpy(out.data(),result,out.size()*sizeof(int32_t));
  double wall=us(start),c=cpu()-cpu0;
  size_t errors=0;
  for(size_t i=0;i<out.size();i++)errors+=out[i]!=oracle[i];
  for(size_t i=out.size();i<n;i++)errors+=result[i]!=0;
  assert(!errors);
  auto release=Clock::now();
  if(rep==7&&arm=="R")w.clear();
  if(rep==7&&arm=="P"){(kind==10?ten_release:full_release)(w.ptr);w.ready=false;}
  double cleanup=us(release);
  auto diff=[](auto x,auto y){return chrono::duration<double,micro>(x-y).count();};
  cout<<n<<','<<op<<','<<batch<<','<<rep<<','<<order<<','<<arm<<','<<kind<<','<<input<<','<<make<<','<<alloc<<','<<diff(t1,start)<<','<<diff(t2,t1)<<','<<diff(t3,t2)<<','<<wall-diff(t3,start)<<','<<wall<<','<<c<<','<<cleanup<<','<<n<<','<<errors<<'\n';
  return wall;
 };
 cout<<fixed<<setprecision(4);
 double scores[2][4];
 for(int i=0;i<4;i++){
  generate(0,i);
  for(int k=0;k<2;k++){int j=(k+i)%2;scores[j][i]=call(probes[j],codes.at(pair[j]),j?"Q1":"Q0",0,i,k);}
 }
 auto start=Clock::now();
 for(auto& s:scores)sort(s,s+4);
 int win=(scores[1][1]+scores[1][2])<(scores[0][1]+scores[0][2]);
 chosen=&probes[win];int kind=chosen->kind;probes[1-win].clear();
 double selection=us(start);
 for(int batch=1;batch<=3;batch++)for(int i=0;i<8;i++){
  generate(batch,i);
  for(int k=0;k<3;k++){
   int j=(seed+op+batch+i+k)%3;
   call(j==0?fresh:j==1?plan:*chosen,kind,j==0?"R":j==1?"P":"F",batch,i,k);
  }
 }
 rusage r;getrusage(RUSAGE_SELF,&r);
 cerr<<"INFO "<<n<<" "<<op<<" "<<kind<<" "<<selection<<" "<<r.ru_maxrss<<endl;
}
