#include <fftw3.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
namespace {
struct FixedFFT {
    std::vector<double> a,b;
    std::vector<int64_t> last;
    fftw_plan forward,inverse,fixed;
    FixedFFT(int n,int cap,int measure):a(2*n+2),b(2*n+2){
        fftw_plan_with_nthreads(cap);
        fftw_set_timelimit(1.0);
        auto z=reinterpret_cast<fftw_complex*>(a.data());
        unsigned flags=measure?FFTW_MEASURE:FFTW_ESTIMATE;
        forward=fftw_plan_dft_r2c_1d(2*n,a.data(),z,flags);
        fixed=fftw_plan_dft_r2c_1d(2*n,b.data(),reinterpret_cast<fftw_complex*>(b.data()),flags);
        inverse=fftw_plan_dft_c2r_1d(2*n,z,a.data(),flags);
    }
    ~FixedFFT(){fftw_destroy_plan(forward);fftw_destroy_plan(inverse);fftw_destroy_plan(fixed);}
};
}
// Separate process for each n, thread budget and planning policy.
extern "C" int fft_fixed(int op,int n,const int64_t* x,const int64_t* y,int64_t* z,int cap,int measure){
    static int ok=fftw_init_threads();
    if(!ok)return -1;
    static FixedFFT f(n,cap,measure);
    if(!f.forward || !f.inverse || !f.fixed)return -1;
    auto a=f.a.data(),b=f.b.data();
    int hit=f.last.size()==size_t(n) && std::equal(f.last.begin(),f.last.end(),y);
    if(!hit){
        f.last.assign(y,y+n);
        std::copy(y,y+n,b);std::fill(b+n,b+2*n,0.);
        fftw_execute(f.fixed);
    }
    for(int j=0;j<n;j++)a[j]=x[op==2?n-1-j:j];
    std::fill(a+n,a+2*n,0.);
    fftw_execute(f.forward);
    for(int j=0;j<=2*n;j+=2){
        double r=a[j],s=a[j+1];
        a[j]=r*b[j]-s*b[j+1];a[j+1]=r*b[j+1]+s*b[j];
    }
    fftw_execute(f.inverse);
    for(int j=0;j<2*n-1;j++)z[j]=llround(a[j]/(2*n));
    return hit;
}
