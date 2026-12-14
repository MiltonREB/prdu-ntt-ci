#include <bits/stdc++.h>
#include <sys/resource.h>
#include <fftw3.h>
using namespace std;
using Clock=chrono::steady_clock;
int main(int argc,char** argv){
 assert(argc==6);
 int n=stoi(argv[1]),l=stoi(argv[2]),op=stoi(argv[3]),seed=stoi(argv[4]),threads=stoi(argv[5]);
 string arm=threads==4?"B":"D";
 vector<int32_t>a(l),b(l),ref(n),out(2*l-1);
 ifstream answers("answers.bin",ios::binary);
 vector<double>x,y;
 fftw_plan fx,fy,inv;
 for(int i=16;i<144;i++){
  int k=16+i%16;
  if(k==16)answers.seekg(0);
  ifstream data("input"+to_string(k),ios::binary);
  assert(data.read((char*)a.data(),4*l).read((char*)b.data(),4*l));
  assert(answers.read((char*)ref.data(),4*n));
  auto c=clock();auto start=Clock::now();
  if(i==16){
   if(threads==4){assert(fftw_init_threads());fftw_plan_with_nthreads(4);}
   x.resize(n+2);y.resize(n+2);
   auto p=[](double*v){return reinterpret_cast<fftw_complex*>(v);};
   fx=fftw_plan_dft_r2c_1d(n,x.data(),p(x.data()),FFTW_ESTIMATE);
   fy=fftw_plan_dft_r2c_1d(n,y.data(),p(y.data()),FFTW_ESTIMATE);
   inv=fftw_plan_dft_c2r_1d(n,p(x.data()),x.data(),FFTW_ESTIMATE);
   assert(fx&&fy&&inv);
  }
  auto ready=Clock::now();
  for(int j=0;j<l;j++){x[j]=a[op==2?l-1-j:j];y[j]=b[j];}
  fill(x.begin()+l,x.end(),0);fill(y.begin()+l,y.end(),0);
  fftw_execute(fx);fftw_execute(fy);
  for(int j=0;j<=n;j+=2){
   double r=x[j],s=x[j+1];x[j]=r*y[j]-s*y[j+1];x[j+1]=r*y[j+1]+s*y[j];
  }
  fftw_execute(inv);
  for(int j=0;j<2*l-1;j++)out[j]=llround(x[j]/n);
  auto stop=Clock::now();double cpu=1e6*(clock()-c)/CLOCKS_PER_SEC;
  assert(equal(out.begin(),out.end(),ref.begin()));
  auto us=[](auto d){return chrono::duration<double,micro>(d).count();};
  cout<<fixed<<setprecision(4)<<n<<','<<op<<','<<i/8<<','<<i%8<<",9,"<<arm<<",0,"<<seed+n+op*100000+k/8*1000+k%8*10<<",0,0,"<<us(ready-start)<<",0,"<<us(stop-ready)<<",0,"<<us(stop-start)<<','<<cpu<<",0,"<<out.size()<<",0,"<<arm<<",0\n";
 }
 fftw_destroy_plan(fx);fftw_destroy_plan(fy);fftw_destroy_plan(inv);
 rusage r;getrusage(RUSAGE_SELF,&r);
 cerr<<"RSS "<<n<<" "<<op<<" 0 9 "<<arm<<" "<<r.ru_maxrss<<endl;
}
