from pathlib import Path
for tag in 'gpk':
    p=Path(f'me032{tag}_core.cpp')
    symbol=f'm_{tag}_workspace'
    p.write_text(p.read_text()+f"""
extern "C" size_t {symbol}(int release){{
    size_t bytes=me032_cache_bytes();
    if(release)cache.reset();
    return bytes;
}}
""")
    m=Path(tag+'.map')
    assert m.read_text().count('local:')==1
    m.write_text(m.read_text().replace('local:',symbol+'; local:'))
