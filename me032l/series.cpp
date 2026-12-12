#include "me032l.h"
#include "me032k_auto.h"
#include <atcoder/convolution>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <random>
#include <thread>
#include <vector>
using namespace std;
using Clock=chrono::steady_clock;
using V=vector<int64_t>;
using M=atcoder::modint998244353;
static V oracle(const V& a,const V& b){
    vector<M>x(a.begin(),a.end()),y(b.begin(),b.end());
    auto z=atcoder::convolution(move(x),move(y));
    V out;
    for(auto v:z)out.push_back(int64_t(v.val())-(v.val()>499122176?998244353:0));
    return out;
}
static void fill_data(V& a,V& b,mt19937& gen){
    for(auto p:{&a,&b})for(auto& x:*p)x=int(gen()%21)-10;
}
int main(int argc,char** argv){
    assert(argc==2);
    bool train=string(argv[1])=="train";
    bool wide=me032i_backend();
    fprintf(stderr,"backend=%d train=%d\n",wide,train);
    ofstream save;ifstream load;
    if(train)save.open("profiles.bin",ios::binary);
    else load.open("profiles.bin",ios::binary);
    unsigned used=0;IResult row{};
    if(!train)puts("n,calls,rep,I_ns,K_ns,L_ns,reuse_ns,K_choice,L_choice,profile_choice,restored");
    assert(me032l_begin(0,1000,nullptr)==-1 && me032l_begin(4194305,1000,nullptr)==-1);
    assert(!me032l_begin(257,1000,nullptr) && !me032l_begin(524288,1000,nullptr));
    for(int n:{256,1024,4096,16384,65536}){
        V a(n),b(n),out(2*n-1);
        mt19937 gen((train?810000:910000)+n);
        unsigned char profile[64]{};
        auto call=[&](auto fn){
            if(fn(1,n,1,a.data(),b.data(),out.data(),&row,1,&used)||used!=1||row.route!=322)abort();
        };
        if(train){
            assert(me032l_begin(n,1000,nullptr)==int(wide));
            assert(!me032l_export(profile));
            for(int j=0;j<18;j++){
                if(!(j%2))fill_data(a,b,gen);
                call(me032l_batch);
            }
            assert(me032l_export(profile)==int(wide));
            assert(save.write(reinterpret_cast<char*>(profile),64));
            continue;
        }
        assert(load.read(reinterpret_cast<char*>(profile),64));
        assert(me032l_begin(n,100,profile)==(wide?2:0));
        int saved=me032l_choice();
        thread other([]{assert(!me032l_choice());});other.join();
        for(int pos:{0,8,16,24,32,63}){
            profile[pos]^=1;assert(!me032l_begin(n,100,profile));profile[pos]^=1;
        }
        assert(!me032l_begin(n*2,100,profile));
        assert(me032l_begin(n,1000,nullptr)==int(wide));
        for(int j=0;j<18;j++){
            fill_data(a,b,gen);call(me032l_batch);assert(out==oracle(a,b));
            if(wide)assert((me032l_choice()<0)==(j<17));
        }
        if(n==256 && wide){
            auto ref=oracle(a,b);
            for(int j=0;j<530;j++){
                call(me032l_batch);assert(out==ref);
                assert((me032l_choice()<0)==(j>=512&&j<529));
            }
        }
        for(int calls:{100,1000})for(int rep=0;rep<4;rep++){
            fill_data(a,b,gen);auto ref=oracle(a,b);
            double ns[4];int kc=0,lc=0,restored=0;
            for(int k=0;k<4;k++){
                int id=(rep+k)%4;
                auto fn=id==0?me032i_batch:id==1?me032k_auto_batch:me032l_batch;
                me032k_reset();
                fill(out.begin(),out.end(),INT64_MIN);
                auto start=Clock::now();
                if(id==1){kc=me032k_tune(n);assert(kc>=0);}
                if(id==2 || id==3){
                    int mode=me032l_begin(n,calls,id==3?profile:nullptr);
                    if(id==3)restored=mode==2;
                    assert(mode==(wide?(id==3?2:int(calls>=256)):0));
                }
                for(int r=0;r<calls;r++)call(fn);
                ns[id]=chrono::duration<double,nano>(Clock::now()-start).count();
                assert(out==ref);
                if(id==2)lc=me032l_choice();
            }
            printf("%d,%d,%d,%.0f,%.0f,%.0f,%.0f,%d,%d,%d,%d\n",n,calls,rep,ns[0],ns[1],ns[2],ns[3],kc,lc,saved,restored);
        }
    }
    if(train){save.close();assert(save);return 0;}
    fprintf(stderr,"PASS profiles=5 series=160 varying=90\n");
}
