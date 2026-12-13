from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033u/adapt.py'))['edit']
edit('bench.cpp',('assert(layout=="U"', 'assert(layout=="V"||layout=="U"'),
 ("if(layout[0]=='U')", """if(layout=="V"||layout[0]=='U')"""),
 ('const int limit=layout==','const int limit=layout=="V"?me033v::limit(n,getenv("CPU_LABEL")):layout=='))
