#include "me032.h"
#include <cassert>
#include <vector>
#include <random>
#include <cstdio>
using V=std::vector<int64_t>;
int main(){
    std::mt19937 gen(320500);
    unsigned count=0,bad=0;size_t coeff=0;
    for(int n:{256,257,509,512,513,1025,2047,4095,4096}){
        for(int delta=-9;delta<=9;delta++){
            int m=1025-n+delta;
            if(m<256)m=4097-n+delta;
            if(m<256)m=257+delta+9;
            V a(n),b(m);
            for(auto p:{&a,&b})for(auto& x:*p)x=int(gen()%101)-50;
            for(int op=0;op<3;op++){
                size_t c=n+(op?m:n)-1;
                V y(c+2,123),z=y;unsigned r=0,s=0;
                auto base=op==1?me031_poly:me031_cross;
                auto fast=op==1?me032_poly:me032_cross;
                int rc=op?base(a.data(),n,b.data(),m,y.data()+1,c,1,1,&s):me031_auto(a.data(),n,y.data()+1,c,1,1,&s);
                int got=op?fast(a.data(),n,b.data(),m,z.data()+1,c,1,1,&r):me032_auto(a.data(),n,z.data()+1,c,1,1,&r);
                assert(!rc&&!got&&r==321u+op&&z==y&&z.front()==123&&z.back()==123);
                count++;coeff+=c;
            }
        }
        for(int pos:{0,1,2,3,n-1}){
            V a(n,1),y(2*n-1,77);
            a[pos]=INT64_MIN;unsigned r=99;
            assert(me032_auto(a.data(),n,y.data(),y.size(),1,1,&r)==2);
            assert(r==99&&y==V(2*n-1,77));bad++;
        }
    }
    me032_release();
    printf("PASS boundary=%u coefficients=%zu extremes=%u\n",count,coeff,bad);
}
