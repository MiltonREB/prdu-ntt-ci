#include <stdint.h>
#include <flint/nmod_poly.h>
void flint_row(int n,const int64_t* a,const int64_t* b,int64_t* c,int rev){
    const int64_t p=998244353;
    nmod_poly_t x,y,z;
    nmod_poly_init2(x,p,n);nmod_poly_init2(y,p,n);nmod_poly_init2(z,p,2*n);
    for(int j=0;j<n;j++){
        int64_t u=a[rev?n-1-j:j],v=b[j];
        nmod_poly_set_coeff_ui(x,j,u<0?u+p:u);
        nmod_poly_set_coeff_ui(y,j,v<0?v+p:v);
    }
    nmod_poly_mul(z,x,y);
    for(int j=0;j<2*n-1;j++){
        int64_t t=nmod_poly_get_coeff_ui(z,j);
        c[j]=t-(t>p/2?p:0);
    }
    nmod_poly_clear(x);nmod_poly_clear(y);nmod_poly_clear(z);
}
