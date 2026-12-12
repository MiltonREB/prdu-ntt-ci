#include "me032f.h"
#include "me032.h"
#include <atcoder/convolution>
#include <algorithm>
#include <chrono>
#include <random>
#include <cassert>
#include <cstdio>
#include <omp.h>
using V=std::vector<int64_t>;
using M=atcoder::modint998244353;
void acl(const int64_t* a,const int64_t* b,int64_t* out,int n,int op){
    std::vector<M> x(n),y(n);
    for(int j=0;j<n;j++){x[j]=a[op==1?j:n-1-j];y[j]=op?b[j]:a[j];}
    auto z=atcoder::convolution(std::move(x),std::move(y));
    for(int j=0;j<2*n-1;j++){
        int v=z[j].val();out[j]=v>499122176?v-998244353:v;
    }
}
void controls(){
    V a(4096,1),b(4096,-1),o(8192,123);
    FResult r[16]{};unsigned used=99;
    for(int k:{1,2,3,4,7,8}){
        assert(!me032f_batch(1,256,k,a.data(),b.data(),o.data(),r,2,&used));
        assert(used==(k<8?1u:2u));
        for(int i=0;i<k;i++)for(int j=0;j<511;j++)assert(o[i*511+j]==abs(255-j)-256);
    }
    assert(!me032f_batch(2,512,4,a.data(),b.data(),o.data(),r,2,&used)&&used==2);
    assert(me032f_batch(1,256,8,a.data(),b.data(),a.data(),r,2,&used)==1);
    assert(me032f_batch(1,256,8,a.data(),nullptr,o.data(),r,2,&used)==1);
    assert(me032f_batch(1,256,0,a.data(),b.data(),o.data(),r,2,&used)==1);
    a[256]=INT64_MIN;
    std::fill(o.begin(),o.end(),123);
    assert(me032f_batch(0,256,8,a.data(),nullptr,o.data(),r,2,&used)==2);
    for(int i=0;i<8;i++)assert(r[i].status==(i==1?2:0));
    for(int j=511;j<1022;j++)assert(o[j]==123);
}
int main(){
    omp_set_dynamic(0);controls();
    puts("op,n,seed,round,E1,F1,F2,ACL1,ACL2");
    size_t direct=0,checked=0;
    constexpr int k=8;
    for(int seed=0;seed<100;seed++){
        std::mt19937 g(320600+seed);
        int n=256<<(seed%5),w=2*n-1;
        V a(k*n),b(k*n),ref(k*w),out(k*w);
        for(auto v:{&a,&b})for(auto& x:*v)x=int(g()%61)-30;
        auto saveA=a,saveB=b;
        for(int op=0;op<3;op++){
            for(int i=0;i<k;i++)acl(a.data()+i*n,b.data()+i*n,ref.data()+i*w,n,op);
            // Full independent schoolbook sum for one rotating row per seed.
            int t=(seed/5)%k;
            V oracle(w);
            for(int i=0;i<n;i++)for(int j=0;j<n;j++)
                oracle[(op==1?i:n-1-i)+j]+=a[t*n+i]*(op?b[t*n+j]:a[t*n+j]);
            assert(std::equal(oracle.begin(),oracle.end(),ref.begin()+t*w));direct+=w;
            FResult rows[k]{};unsigned used=0;
            auto run=[&](int id){
                std::fill(out.begin(),out.end(),INT64_MIN);
                auto start=std::chrono::steady_clock::now();
                int rc=0;
                if(id==0){
                    for(int i=0;i<k;i++){
                        auto x=a.data()+i*n,y=b.data()+i*n,z=out.data()+i*w;
                        rc|=op?(op==1?me032_poly:me032_cross)(x,n,y,n,z,w,1,1,&rows[i].route)
                              :me032_auto(x,n,z,w,1,1,&rows[i].route);
                    }
                }else if(id<=2){
                    rc=me032f_batch(op,n,k,a.data(),op?b.data():nullptr,out.data(),rows,id,&used);
                }else if(id==3){
                    for(int i=0;i<k;i++)acl(a.data()+i*n,b.data()+i*n,out.data()+i*w,n,op);
                }else{
                    #pragma omp parallel num_threads(2)
                    {
                        #pragma omp master
                        used=omp_get_num_threads();
                        #pragma omp for schedule(static)
                        for(int i=0;i<k;i++)acl(a.data()+i*n,b.data()+i*n,out.data()+i*w,n,op);
                    }
                }
                double ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count();
                assert(!rc && out==ref && a==saveA && b==saveB);
                if(id<3){for(auto row:rows)assert(row.route==321u+op);}
                if(id==1||id==2||id==4)assert(used==(id==1?1u:2u));
                checked+=out.size();
                return ns;
            };
            for(int id=0;id<5;id++)run(id);
            for(int round=0;round<5;round++){
                double ns[5];
                for(int i=0;i<5;i++){int id=(i+seed+round)%5;ns[id]=run(id);}
                printf("%s,%d,%d,%d,%.0f,%.0f,%.0f,%.0f,%.0f\n",op==0?"auto":op==1?"poly":"cross",n,320600+seed,round,ns[0],ns[1],ns[2],ns[3],ns[4]);
            }
        }
    }
    fprintf(stderr,"PASS checks=%zu schoolbook=%zu controls=OK workers=2\n",checked,direct);
}
