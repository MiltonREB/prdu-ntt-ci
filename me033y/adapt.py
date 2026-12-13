from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033x/adapt.py'))['edit']
edit('bench.cpp',
 ('bool isX=layout[0]', '''bool useY=layout=="Y", singleY=layout=="Y1"||layout=="Y1B";
 bool isX=useY||singleY||layout[0]'''),
 ('int limit=layout=="X1"?1:', 'int limit=(singleY||layout=="X1")?1:'),
 ('spread=t>=2;qpin=spread;', '''spread=t>=2;qpin=spread;
    if(singleY){
      lean=false;storage=me033t::Storage::reuse;
      tile=layout=="Y1"?16384:4096;
    }
    if(useY){
      assert(cap==4);
      xp.trials=2;
      auto r0=Clock::now();
      profile="y12-"+to_string(n)+"-"+to_string(op);
      key="y12-v1-"+topology+"-"+to_string(l)+"-"+identity(n,op,avail,cap);
      int saved=0;
      hit=me033p::load_choice(profile,key,cap,saved)&&(saved==2||saved==4);
      if(hit){xp.trials=0;t=saved;}
      read_us=us(r0);
    }'''),
 ('double elapsed=us(tick);', '''double elapsed=us(tick);'''),
 ('size_t errors=0;for(size_t j=0;j<n;j++)', '''if(useY&&!hit&&rep==5){
    auto w0=Clock::now();
    save_profile(profile,key,selected,scores[selected]);
    write_us=us(w0);
 }
 size_t errors=0;for(size_t j=0;j<n;j++)'''),
 ('if(rep<8)ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),4*l).write((char*)v.data(),4*l);',''))
