from pathlib import Path
g=Path("me032g.cpp").read_text()
Path("region.inc").write_text(g[g.index("namespace {"):g.index('extern "C"')])
# Reuse the exact wide butterflies on one slice of a stage.
s=Path('deps/wide.inc').read_text()
s=s[s.index('template<bool F> WIDE static void stage'):s.index('#undef WIDE')]
s=s.replace('WIDE static void stage(', '__attribute__((target("avx512f,avx2"))) static void slice(size_t begin,size_t end,')
s=s[:s.index('    if(h<8)')]+'''    constexpr size_t i=0;
    {
        for(size_t j=begin;j<end;j+=16){
'''+s[s.index('            auto b=a+i+j;'):]
assert s.count('auto b=a+i+j;')==1
Path('slice.inc').write_text('namespace h512 {\n'+s)
