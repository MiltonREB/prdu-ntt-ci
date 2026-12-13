from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033w/adapt.py'))['edit']
edit('bench.cpp',
 ('#include "selector.hpp"','#include "selector.hpp"\n#include "x.hpp"'),
 ('bool spread=layout','''bool isX=layout[0]=='X';
 me033x::Plan xp{};
 bool lean=layout=="W12";
 bool spread=layout'''),
 ('assert(layout=="W"', 'assert(isX||layout=="W"'),
 ('if(layout=="W"||layout=="W12"', 'if(isX||layout=="W"||layout=="W12"'),
 ('if(layout=="W"){spread=true;', '''if(isX){
    int limit=layout=="X1"?1:layout=="X2"?2:4;
    xp=me033x::select(n,min(cap,limit),layout=="X"?(96u<<20):12*n-8);
    if(!xp.team)return 42;
    lean=xp.lean;t=xp.team;tile=t==1?65536:16384;
    spread=t>=2;qpin=spread;
   }
   if(layout=="W"){spread=true;'''),
 ('compact&&layout!="W12"', 'compact&&!lean'),
 ('if(layout=="W12")plan', 'if(lean)plan'),
 ('if(layout=="W12")linear_k<false,true>', 'if(lean&&t==2)linear_k<true,true>(*plan,a.data(),b.data(),u.data(),v.data(),output,op==2,t,l,tile); else if(lean)linear_k<false,true>'),
 ('layout=="W12"?3:', 'lean?3:'),
 ('if(layout=="W"){\n   if(rep<6)', '''if(xp.trials)t=rep<6?xp.probe(rep,seed+op):selected;
 if(layout=="W"){
   if(rep<6)'''),
 ('if(layout=="W"&&rep<6)', '''if(xp.trials&&rep<6){
    times[t][rep/xp.trials]=us(tick);
    if(rep==5){
      for(int h=xp.trials==3?1:2;h<=4;h*=2){
       sort(times[h],times[h]+6/xp.trials);
       scores[h]=xp.trials==3?(times[h][0]+times[h][1])/2:times[h][1];
      }
      selected=xp.finish(scores);
    }
 }
 if(layout=="W"&&rep<6)'''),
 ('if(ref){\n \n fillin','''if(ref){
 if(rep<8)ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),4*l).write((char*)v.data(),4*l);
 fillin'''))
