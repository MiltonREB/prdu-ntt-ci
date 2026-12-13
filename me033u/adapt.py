from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033t/adapt.py'))['edit']
edit('bench.cpp',('assert(layout=="RVEL-M"', '''assert(layout=="U"||layout=="U14"||layout=="U2"||layout=="U1"||layout=="RVEL-M"'''),
 ('auto choice=decision.team;', '''if(layout[0]=='U'){
          const int limit=layout=="U2"?2:layout=="U1"?1:4;
          auto pick=me033u::choose(n,min(cap,limit),Goal::latency,
             (layout=="U"?20:14)*n-8,__builtin_cpu_is("amd"));
          if(!pick.team.workers)return 42;
          decision={pick.team,pick.storage};
       }
       auto choice=decision.team;'''),
 ('int count=(n==(1u<<23) && (layout=="RVEL"||reuse))?32:8;', 'int count=8;'),
 ("<<event<<", "<<int(storage)<<"))
