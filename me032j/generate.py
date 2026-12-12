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
core=core.replace('#include "n0921i.inc"','#include "n0921i.inc"\n#include "fast.inc"')
start=core.index('        std::fill(a.begin()+n,a.begin()+N,0);',core.index('static int pair_transform') if 'static int pair_transform' in core else core.index('encode_block(x,n,a.data(),cross)'))
end=core.index('        if(__builtin_cpu_supports("avx512ifma"))',start)
assert 'plan.dif(b,1);' in core[start:end]
core=core[:start]+"""        const auto& plan=state.plan;
        padded_dif(plan,a,n);
        padded_dif(plan,b,m);
"""+core[end:]
assert core.count('if(__builtin_cpu_supports("avx512ifma"))')==1
write('me032k_core.cpp',core.replace('if(__builtin_cpu_supports("avx512ifma"))','if(n>=1024 && __builtin_cpu_supports("avx512ifma"))'))
