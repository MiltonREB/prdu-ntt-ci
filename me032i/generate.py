from pathlib import Path
header=Path('me032g.h').read_text()
core=Path('me032h_core.cpp').read_text().replace('n0921h.inc','n0921i.inc')
for tag in ['w','p','i']:
    # ABI uses a single shared row type across the selector boundary.
    h=header.replace('me032g_',f'me032{tag}_').replace('G_',tag.upper()+'_')
    h=h.replace('typedef struct { int status; uint32_t route; } GResult;',f'#include "me032g.h"\ntypedef GResult {tag.upper()}Result;')
    if tag=='i': h=h.replace('int me032i_batch','int me032i_backend(void);\nint me032i_batch')
    Path(f'me032{tag}.h').write_text(h)
    if tag=='i':continue
    Path(f'me032{tag}.cpp').write_text(Path('me032g.cpp').read_text().replace('me032g',f'me032{tag}'))
    Path(f'{tag}.map').write_text('{ global: me032'+tag+'_batch; local: *; };\n')
    text=core
    if tag=='w':
        old='products8(a.data(),b.data(),a.data(),N);'
        assert text.count(old)==1
        text=text.replace(old,'if(__builtin_cpu_supports("avx512ifma")) h512::products_ifma(a.data(),b.data(),N);\n        else '+old)
    Path(f'me032{tag}_core.cpp').write_text(text)
