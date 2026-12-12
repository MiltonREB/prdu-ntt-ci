#include "me032k_auto.h"
#include <chrono>
#include <random>
#include <vector>
#include <algorithm>
#include <cstdio>
#include <cassert>
#include <thread>
using namespace std;
using Clock=chrono::steady_clock;
int main(){
 puts("n,rep,choice,net100_pct,net1000_pct,I100_ns,K100_ns,I1000_ns,K1000_ns");
 for(int n:{256,1024,4096,16384,65536}){
  vector<int64_t>a(n),b(n),x(2*n-1),y(2*n-1);mt19937 g(n+131480);
  for(auto v:{&a,&b})for(auto& t:*v)t=int(g()%21)-10;
  unsigned used;IResult row{};
  for(int rep=0;rep<4;rep++){
   me032k_reset();assert(!me032k_choice(n));
   double ns[2][2]={};int choice=0;
   for(int i=0;i<2;i++){
    int k=(rep+i)%2;
    auto fn=k?me032k_auto_batch:me032i_batch;
    auto out=k?y.data():x.data();
    auto t=Clock::now();
    if(k){choice=me032k_tune(n);assert(choice>=0);}
    for(int r=1;r<=1000;r++){
     if(fn(1,n,1,a.data(),b.data(),out,&row,1,&used))abort();
     if(r==100||r==1000)ns[k][r==1000]=chrono::duration<double,nano>(Clock::now()-t).count();
    }
   }
   assert(x==y && choice==me032k_choice(n));
   thread other([&]{assert(me032k_choice(n)==0);});other.join();
   printf("%d,%d,%d,%.3f,%.3f,%.0f,%.0f,%.0f,%.0f\n",n,rep,choice,100*(1-ns[1][0]/ns[0][0]),100*(1-ns[1][1]/ns[0][1]),ns[0][0],ns[1][0],ns[0][1],ns[1][1]);fflush(stdout);
  }
 }
}
