from pathlib import Path
def read(name):return Path(name).read_text()
def write(name,s):Path(name).write_text(s)
for tag in 'jk':
    h=read('me032i.h').replace('me032i', 'me032'+tag).replace('IResult',tag.upper()+'Result').replace('I_',tag.upper()+'_')
    decl='int me032'+tag+'_backend(void);'
    write('me032'+tag+'.h',h.replace(decl,'int me032j_backend(unsigned op,size_t n);' if tag=='j' else ''))
write('me032k.cpp',read('me032p.cpp').replace('me032p','me032k'))
write('k.map',read('p.map').replace('me032p','me032k'))
core=read('me032w_core.cpp')
start=core.index('#if AVX')
end=core.index('static VEC void decode_auto')
core=core[:start]+'#if AVX\n#include "fast.inc"\n'+core[end:]
assert core.count('if(__builtin_cpu_supports("avx512ifma"))')==1
write('me032k_core.cpp',core.replace('if(__builtin_cpu_supports("avx512ifma"))','if(n>=1024 && __builtin_cpu_supports("avx512ifma"))'))
