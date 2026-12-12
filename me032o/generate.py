from pathlib import Path
import sys
src=Path(sys.argv[1]).read_text()
s=src[src.index('struct Team'):src.index('};\n}\nextern "C"')+2]
s=s.replace('struct Team','template<size_t chunk,bool sync> struct Team')
assert s.count('#pragma omp barrier')==4
s=s.replace('#pragma omp barrier','if constexpr(sync){\n#pragma omp barrier\n        }')
Path('team.inc').write_text(s)
