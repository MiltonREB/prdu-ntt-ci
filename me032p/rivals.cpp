#include <atcoder/convolution>
#include <omp.h>
#include <cmath>
#include <memory>
#include <vector>
#ifdef EXTERNAL
#include <hexl/hexl.hpp>
#include <fftw3.h>
extern "C" void flint_row(int n,const int64_t* a,const int64_t* b,int64_t* c,int rev);
#endif
using namespace std;
constexpr int64_t mod=998244353;
struct Plan {
    using Z=atcoder::modint998244353;
    int id,n;
#ifdef EXTERNAL
    unique_ptr<intel::hexl::NTT> h;
    vector<uint64_t> x,y;
    vector<double> u,v;
    fftw_plan fa,fb,inv;
#endif
    Plan(int i,int length):id(i),n(length){
#ifdef EXTERNAL
        if(id==1){
            h.reset(new intel::hexl::NTT(2*n,mod));x.resize(2*n);y.resize(2*n);
        }
        if(id==2){
            u.resize(2*n+2);v.resize(2*n+2);
            auto f=[](double* p){return reinterpret_cast<fftw_complex*>(p);};
            fa=fftw_plan_dft_r2c_1d(2*n,u.data(),f(u.data()),FFTW_ESTIMATE);
            fb=fftw_plan_dft_r2c_1d(2*n,v.data(),f(v.data()),FFTW_ESTIMATE);
            inv=fftw_plan_dft_c2r_1d(2*n,f(u.data()),u.data(),FFTW_ESTIMATE);
        }
#endif
    }
    ~Plan(){
#ifdef EXTERNAL
        if(id==2){fftw_destroy_plan(fa);fftw_destroy_plan(fb);fftw_destroy_plan(inv);}
#endif
    }
    void run(const int64_t* a,const int64_t* b,int64_t* out,bool rev){
        if(id==0){
            vector<Z> p(n),q(n);
            for(int j=0;j<n;j++){p[j]=a[rev?n-1-j:j];q[j]=b[j];}
            auto z=atcoder::convolution(move(p),move(q));
            for(int j=0;j<2*n-1;j++){int64_t t=z[j].val();out[j]=t-(t>mod/2?mod:0);}
        }
#ifdef EXTERNAL
        if(id==1){
            for(int j=0;j<n;j++){
                auto s=a[rev?n-1-j:j],t=b[j];x[j]=s<0?s+mod:s;y[j]=t<0?t+mod:t;
            }
            fill(x.begin()+n,x.end(),0);fill(y.begin()+n,y.end(),0);
            h->ComputeForward(x.data(),x.data(),1,1);
            h->ComputeForward(y.data(),y.data(),1,1);
            intel::hexl::EltwiseMultMod(x.data(),x.data(),y.data(),2*n,mod,1);
            h->ComputeInverse(x.data(),x.data(),1,1);
            for(int j=0;j<2*n-1;j++)out[j]=int64_t(x[j])-(x[j]>mod/2?mod:0);
        }
        if(id==2){
            for(int j=0;j<n;j++){u[j]=a[rev?n-1-j:j];v[j]=b[j];}
            fill(u.begin()+n,u.end(),0);fill(v.begin()+n,v.end(),0);
            fftw_execute(fa);fftw_execute(fb);
            for(int j=0;j<=2*n;j+=2){
                double r=u[j],s=u[j+1];u[j]=r*v[j]-s*v[j+1];u[j+1]=r*v[j+1]+s*v[j];
            }
            fftw_execute(inv);
            for(int j=0;j<2*n-1;j++)out[j]=llround(u[j]/(2*n));
        }
        if(id==3)flint_row(n,a,b,out,rev);
#endif
    }
};
static vector<unique_ptr<Plan>> plans;
extern "C" int rival(int id,int op,int n,int count,const int64_t* a,const int64_t* b,int64_t* out,int cap){
    int team=min(count,cap),used=0;
    if(!plans.empty() && (plans[0]->id!=id || plans[0]->n!=n))plans.clear();
    while(int(plans.size())<team)plans.emplace_back(new Plan(id,n));
    #pragma omp parallel num_threads(team)
    {
        #pragma omp master
        used=omp_get_num_threads();
        #pragma omp for schedule(static)
        for(int r=0;r<count;r++)
            plans[omp_get_thread_num()]->run(a+r*n,(op?b:a)+r*n,out+r*(2*n-1),op!=1);
    }
    return used;
}
