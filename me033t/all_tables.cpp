static uint64_t pow_ref(uint64_t a,uint64_t e){
 uint64_t v=1;
 while(e){if(e&1)v=v*a%998244353ULL; a=a*a%998244353ULL;e>>=1;}
 return v;
}
int main(){
 cout<<"N,pairs_checked,table_bytes_saved,errors\n";
 for(size_t n=8192;n<=(1u<<23);n*=2){
  Plan p(n/2,2,false,true);
  size_t errors=0,checked=0;
  for(size_t h=1;h<=n/2;h*=2){
   uint64_t w=1,step=pow_ref(3,998244352/(2*h));
   assert(pow_ref(step,h)==998244352);
   for(size_t j=0;j<h;j+=8){
    uint32_t roots[8]={},quot[8]={};
    if(h==n/2){
      st(roots,outer8(p.roots.get(),h,j,true));
      st(quot,outer8(p.quot.get(),h,j,true));
    }
    for(size_t k=0;k<8&&j+k<h;k++){
      size_t idx=h-1+j+k;
      uint32_t r=h==n/2?roots[k]:p.roots[idx], q=h==n/2?quot[k]:p.quot[idx];
      errors+=r!=w || q!=((w<<32)/998244353ULL);
      checked++;w=w*step%998244353ULL;
    }
   }
  }
  cout<<n<<','<<checked<<','<<2*n<<','<<errors<<endl;
  assert(!errors && checked==n-1);
 }
}
