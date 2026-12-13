from pathlib import Path
p=Path('bench.cpp')
s=p.read_text()
for a,b in [('#include "x.hpp"','#include "x.hpp"\n#include "counters.hpp"'),
 ('long base=rss();','Counter refs(PERF_COUNT_HW_CACHE_REFERENCES),miss(PERF_COUNT_HW_CACHE_MISSES);long base=rss();'),
 ('double c=cpu();auto tick=Clock::now();','refs.start();miss.start();double c=cpu();auto tick=Clock::now();'),
 ('double elapsed=us(tick);c=cpu()-c;','double elapsed=us(tick);c=cpu()-c;auto misses=miss.stop(),references=refs.stop();'),
 ('<<write_us<<',"<<write_us<<','<<references<<','<<misses<<")]:
 assert a in s,a
 s=s.replace(a,b)
p.write_text(s)
