#include <bits/stdc++.h>
#include <sys/resource.h>
#include "rivals.cpp"
using namespace std;
using Clock=chrono::steady_clock;
int main(int argc,char** argv){
 assert(argc==6);
 int n=stoi(argv[1]),l=stoi(argv[2]),op=stoi(argv[3]),seed=stoi(argv[4]);
 string arm=argv[5];
 int id=arm=="X"?1:arm=="B"?2:3;
 assert(id!=1||n<=4194304);
 vector<int32_t>a(l),b(l),ref(n),out(2*l-1);
 ifstream answers("answers.bin",ios::binary);
 unique_ptr<Plan> plan;
 for(int i=16;i<32;i++){
  ifstream data("input"+to_string(i),ios::binary);
  assert(data.read((char*)a.data(),4*l).read((char*)b.data(),4*l));
  assert(answers.read((char*)ref.data(),4*n));
  auto c=clock();auto start=Clock::now();
  if(!plan){
   if(id==2){assert(fftw_init_threads());fftw_plan_with_nthreads(4);}
   plan=make_unique<Plan>(id,l);
  }
  auto ready=Clock::now();
  plan->run(a.data(),b.data(),out.data(),op==2);
  auto stop=Clock::now();double cpu=1e6*(clock()-c)/CLOCKS_PER_SEC;
  assert(equal(out.begin(),out.end(),ref.begin()));
  auto us=[](auto d){return chrono::duration<double,micro>(d).count();};
  cout<<fixed<<setprecision(4)<<n<<','<<op<<','<<i/8<<','<<i%8<<",9,"<<arm<<",0,"<<seed+n+op*10000+i/8*1000+i%8*10<<",0,0,"<<us(ready-start)<<",0,"<<us(stop-ready)<<",0,"<<us(stop-start)<<','<<cpu<<",0,"<<out.size()<<",0,"<<arm<<",0\n";
 }
 rusage r;getrusage(RUSAGE_SELF,&r);
 cerr<<"RSS "<<n<<" "<<op<<" 0 9 "<<arm<<" "<<r.ru_maxrss<<endl;
}
