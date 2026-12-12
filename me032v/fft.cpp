#include <fftw3.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
#include <memory>
namespace {
struct FFT {
    std::vector<double> u,v;
    fftw_plan a,b,inv;
    FFT(int n,int cap):u(2*n+2),v(2*n+2){
        fftw_plan_with_nthreads(cap);
        auto x=reinterpret_cast<fftw_complex*>(u.data());
        auto y=reinterpret_cast<fftw_complex*>(v.data());
        a=fftw_plan_dft_r2c_1d(2*n,u.data(),x,FFTW_ESTIMATE);
        b=fftw_plan_dft_r2c_1d(2*n,v.data(),y,FFTW_ESTIMATE);
        inv=fftw_plan_dft_c2r_1d(2*n,x,u.data(),FFTW_ESTIMATE);
    }
    ~FFT(){fftw_destroy_plan(a);fftw_destroy_plan(b);fftw_destroy_plan(inv);}
};
}
// One size, operation and requested thread count per isolated benchmark process.
extern "C" int fft_row(int op,int n,const int64_t* x,const int64_t* y,int64_t* z,int cap){
    static int ok=fftw_init_threads();
    if(!ok)return 0;
    static FFT f(n,cap);
    if(!f.a || !f.b || !f.inv)return 0;
    auto u=f.u.data(),v=f.v.data();
    for(int j=0;j<n;j++)u[j]=x[op==2?n-1-j:j];
    std::fill(u+n,u+2*n,0.);
    fftw_execute(f.a);
    if(op){
        std::copy(y,y+n,v);std::fill(v+n,v+2*n,0.);
        fftw_execute(f.b);
    }
    for(int j=0;j<=2*n;j+=2){
        double r=u[j],s=u[j+1];
        u[j]=op?r*v[j]-s*v[j+1]:r*r+s*s;
        u[j+1]=op?r*v[j+1]+s*v[j]:0.;
    }
    fftw_execute(f.inv);
    if(op)for(int j=0;j<2*n-1;j++)z[j]=llround(u[j]/(2*n));
    else for(int j=0;j<n;j++)z[n-1+j]=z[n-1-j]=llround(u[j]/(2*n));
    return cap;
}
