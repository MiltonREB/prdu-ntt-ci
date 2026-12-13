from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033y/adapt.py'))['edit']
edit('bench.cpp',
 ('if(ref){\n \n fillin','''if(ref){
 ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),4*l).write((char*)v.data(),4*l);
 fillin'''),
 ('if(useY){\n      assert(cap==4);','''if(useY){
      string mode=getenv("MODE");
      string form=getenv("FORM");
      lean=form!="14";
      assert(cap==4);'''),
 ('profile="y12-"','profile="a1-"+mode+"-"+form+"-"'),
 ('key="y12-v1-"','key="a1-"+mode+"-"+form+"-"'),
 ('<<write_us<<','<<write_us<<\',\'<<(force_avx2?256:512)<<'))
