#include "me032k_auto.h"
#include "me032j.h"
#include <algorithm>
#include <chrono>
#include <random>
#include <vector>
namespace {
thread_local int table[19]{};
int slot(size_t n){
    return n>=256 && n<=262144 && !(n&(n-1)) ? __builtin_ctzl(n) : -1;
}
}
extern "C" int me032k_choice(size_t n){
    int i=slot(n);
    return i<0 ? 0 : table[i];
}
extern "C" void me032k_reset(){std::fill_n(table,19,0);}
extern "C" int me032k_tune(size_t n){
    if(!n || n>4194304)return -1;
    int i=slot(n);
    if(i<0 || !me032i_backend())return 0;
    table[i]=0;
    try{
        using Clock=std::chrono::steady_clock;
        std::vector<int64_t> a(n),b(n),x(2*n-1),y(2*n-1);
        std::mt19937 gen(841000+n);
        double gains[8];int wins=0;
        for(int r=0;r<10;r++){
            if(!(r%2))for(auto buf:{&a,&b})for(auto& v:*buf)v=int(gen()%21)-10;
            double ns[2];
            for(int j=0;j<2;j++){
                int id=(j+r)%2;
                auto fn=id?me032j_batch:me032i_batch;
                auto out=id?y.data():x.data();
                unsigned used=0;IResult row{};
                auto t=Clock::now();
                if(fn(1,n,1,a.data(),b.data(),out,&row,1,&used))return -1;
                ns[id]=std::chrono::duration<double,std::nano>(Clock::now()-t).count();
                if(used!=1 || row.status || row.route!=322 || ns[id]<=0)return -1;
            }
            if(x!=y)return -1;
            if(r>=2){gains[r-2]=1-ns[1]/ns[0];wins+=ns[1]<ns[0];}
        }
        std::sort(gains,gains+8);
        table[i]=wins>=6 && gains[3]+gains[4]>=0.06;
        return table[i];
    }catch(...){return -1;}
}
extern "C" int me032k_auto_batch(unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    auto fn=(op==1 && count==1 && workers==1 && me032k_choice(n))?me032j_batch:me032i_batch;
    return fn(op,n,count,a,b,out,rows,workers,used);
}
