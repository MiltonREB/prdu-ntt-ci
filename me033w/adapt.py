from pathlib import Path
import runpy
edit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'me033v/adapt.py'))['edit']
edit('deps/n0921e.inc',('bool packed=false;', 'uint32_t oddW=0; bool packed=false;'))
edit('kernel.hpp',('template<bool two=false>', '''static inline __m256i repeat_even(const uint32_t *table,size_t l,size_t j){
 auto e=_mm_loadu_si128((const __m128i*)(table+l/2-1+j/2));
 return _mm256_set_m128i(_mm_unpackhi_epi32(e,e),_mm_unpacklo_epi32(e,e));
}
template<bool two=false,bool lean=false>'''),
 ('const bool odd=','''const auto ow=_mm256_set1_epi32(p.oddW),oq=_mm256_set1_epi32(uint32_t((uint64_t(p.oddW)<<32)/P));
 auto outer=[&](__m256i val,size_t j){
   if constexpr(lean){
     auto z=mulv(val,repeat_even(r,l,j),repeat_even(q,l,j));
     return _mm256_blend_epi32(z,mulv(z,ow,oq),0xaa);
   }else return mulv(val,outer8(r,l,j,p.packed),outer8(q,l,j,p.packed));
 };
 const bool odd='''),
 ('r[p.packed?((i%2?l:l/2)-1+i/2):l-1+i]', '(lean?mul(r[l/2-1+i/2],i%2?p.oddW:1):r[p.packed?((i%2?l:l/2)-1+i/2):l-1+i])'),
 ('auto w=outer8(r,l,j,p.packed),wq=outer8(q,l,j,p.packed);',''),
 ('mulv(x,w,wq)','outer(x,j)'),('mulv(y,w,wq)','outer(y,j)'),
 ('mulv(ld(a+l+j),outer8(r,l,j,p.packed),outer8(q,l,j,p.packed))','outer(ld(a+l+j),j)'))
edit('bench.cpp',
 ('assert(layout=="V"', 'assert(layout=="W"||layout=="W12"||layout=="V"'),
 ('if(layout=="V"||layout[0]', 'if(layout=="W"||layout=="W12"||layout=="V"||layout[0]'),
 ('if(spread)assert(sscanf', 'if(layout=="W"){spread=true;qpin=true;assert(cap==4);} if(spread)assert(sscanf'),
 ('n,t,false,compact);','n,t,false,compact&&layout!="W12"); if(layout=="W12")plan->oddW=power(3,(P-1)/n);'),
 ('int count=8;', '''const int count=atoi(getenv("REPS"));
 double times[5][3]={};
 int selected=me033v::limit(n,getenv("CPU_LABEL"));
 const int phase=(seed+op)%2;'''),
 ('rep%8','rep'),
 ('ofstream("in"+to_string(rep),ios::binary).write((char*)u.data(),4*l).write((char*)v.data(),4*l);',''),
 ('int event=0;', '''int event=0;
 if(layout=="W"){
   if(rep<6)t=((rep+phase)%2)?4:2;
   else t=selected;
 }'''),
 ('{if(t==2)linear_k<true>', '''{if(layout=="W12")linear_k<false,true>(*plan,a.data(),b.data(),u.data(),v.data(),output,op==2,t,l,tile);
 else if(t==2)linear_k<true>'''),
 ('double elapsed=us(tick);', '''if(layout=="W"&&rep<6){
    times[t][rep/2]=us(tick);
    if(rep==5){
      for(int h:{2,4}){sort(times[h],times[h]+3);scores[h]=times[h][1];}
      if(scores[2]<0.97*scores[4])selected=2;
      if(scores[4]<0.97*scores[2])selected=4;
    }
 }
 double elapsed=us(tick);'''),
 ('<<int(storage)<<','<<(layout=="W12"?3:int(storage))<<'))
