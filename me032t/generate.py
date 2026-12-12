from pathlib import Path
root=Path(__file__).parent
for tag,suffix in [('g','t8'),('k','t16')]:
    core=Path(f'me032{tag}_core.cpp').read_text()
    start=core.index('static VEC void decode_pair')
    end=core.index('#endif',start)
    replacement=(root/'output.inc').read_text()
    if tag=='g':replacement+=(root/'padded8.inc').read_text()
    core=core[:start]+replacement+core[end:]
    start=core.index('        std::fill(a.begin()+n')
    end=core.index('        a[0]=mul',start)
    core=core[:start]+'        padded_dif(plan,a,n);\n'+core[end:]
    if tag=='g':
        start=core.index('        std::fill(a.begin()+n')
        end=core.index('        products8',start)
        core=core[:start]+'''        const auto& plan=state.plan;
        padded_dif(plan,a,n);
        padded_dif(plan,b,m);
'''+core[end:]
    assert core.count('padded_dif(plan,')==3
    Path(suffix+'_core.cpp').write_text(core)
    batch=Path(f'me032{tag}.cpp').read_text().replace(f'me032{tag}_batch','me032'+suffix+'_batch')
    Path(suffix+'.cpp').write_text(batch)
    Path(suffix+'.map').write_text('{ global: me032'+suffix+'_batch; local: *; };\n')
