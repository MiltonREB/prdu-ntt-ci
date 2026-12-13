# Applied in a disposable build directory AFTER compiling the controls.
from pathlib import Path
import re
def patch(file,pairs):
 p=Path(file)
 s=p.read_text()
 for a,b in pairs:
  assert a in s,a
  s=s.replace(a,b)
 p.write_text(s)
f='deps/n0921e.inc'
patch(f,[
 ('static bool force_avx2=false;', '#include "recover.hpp"\nstatic bool force_avx2=false;'),
 ('roots(new uint32_t[(pack?size+size/2:size)-1])','roots(nullptr)'),
 ('packed=pack;', 'assert(!pack && simd && n>=4096); packed=pack;'),
 ('st(roots+i,v);',''),('roots[i+j]=seed[j];',''),
 ('root_block(roots.get()+h-1+j,','root_block(nullptr,'),
 ('roots[h-1+j]=w;', ''),('roots[g-1+j]=roots[2*g-1+2*j];','')])
p=Path(f)
s=p.read_text()
lo=s.index('static VEC void fused(')
hi=s.index('// Barrett reduction:',lo)
chunk=re.sub(r'ld\([wz]\+j(?:\+h)?\)',lambda m:'z10::roots('+m[0]+')',s[lo:hi])
assert chunk.count('z10::roots(')==10
p.write_text(s[:lo]+chunk+s[hi:])
# All root pointers for large stages alias the Shoup table. The first
# fifteen roots of the small stage are materialized on the stack per call.
patch('kernel.hpp',[
 ('const uint32_t *r=p.roots.get(),*q=p.quot.get();','''const uint32_t *r=p.quot.get(),*q=r;
 assert(force_avx2 && lean && !p.packed && p.oddW);
 alignas(32) uint32_t tiny[16];
 for(int h=0;h<15;h++)tiny[h]=z10::root(q[h]);'''),
 ('repeat_even(r,l,j),repeat_even(q,l,j)','z10::roots(repeat_even(q,l,j)),repeat_even(q,l,j)'),
 ('mul(r[l/2-1+i/2],','mul(z10::root(q[l/2-1+i/2]),'),
 ('ptr,0,block,h,true,r+h-1,q+h-1,r+2*h-1,q+2*h-1','ptr,0,block,h,true,tiny+h-1,q+h-1,tiny+2*h-1,q+2*h-1'),
 ('x,0,block,h,true,r+h-1,q+h-1,r+2*h-1,q+2*h-1','x,0,block,h,true,tiny+h-1,q+h-1,tiny+2*h-1,q+2*h-1')])
patch('bench.cpp',[('bool compact=storage==','assert(lean && force_avx2 && (layout=="W12"||layout=="X1"));bool compact=storage=='),('lean?3:', 'lean?4:')])
