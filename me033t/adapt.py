from pathlib import Path
def edit(file,*pairs):
 p=Path(file)
 s=p.read_text()
 for a,b in pairs:
  assert a in s,a
  s=s.replace(a,b)
 p.write_text(s)
edit('kernel.hpp',('bool corr,int threads','bool corr,int threads,size_t actual,size_t tile'),
 ('std::min(top,size_t(4096))','std::min(top,tile)'),
 ('   auto x=_mm256_loadu_si256((const __m256i*)(u+(corr?l-j-8:j)));','''   if(j>=actual){
     auto zero=_mm256_setzero_si256();
     st(a+j,zero);st(a+j+l,zero);st(b+j,zero);st(b+j+l,zero);
     continue;
   }
   if(j+8>actual){
     for(size_t i=j;i<j+8;i++){
       int x=i<actual?u[corr?actual-1-i:i]:0,y=i<actual?v[i]:0;
       a[i]=x<0?P+x:x;b[i]=y<0?P+y:y;
       a[i+l]=mul(a[i],r[l-1+i]);b[i+l]=mul(b[i],r[l-1+i]);
     }
     continue;
   }
   auto x=_mm256_loadu_si256((const __m256i*)(u+(corr?actual-j-8:j)));'''))
edit('bench.cpp',('l=n/2;', '''l=stoul(getenv("LENGTH"));
 assert(l>n/4 && l<=n/2);
 size_t tile=stoul(getenv("TILE"));
 assert(tile==1024 || tile==4096 || tile==16384);'''),
 ('A[i+l]=B[i+l]=0;', '}\n for(size_t i=l;i<n;i++){A[i]=B[i]=0;'),
 ('2*n).write((char*)v.data(),2*n)','4*l).write((char*)v.data(),4*l)'),
 ('l,n-2,n-1','l,2*l-2,2*l-1'),
 ('op==2,t);','op==2,t,l,tile);'))
edit('rivals.cpp',('int id,n;', 'int id,n; int padded=std::stoi(getenv("PADDED"));'),
 ('2*n+2','padded+2'),('1d(2*n,','1d(padded,'),('j<=2*n;','j<=padded;'),('u[j]/(2*n)','u[j]/padded'))
edit('external.cpp',('Plan p(id,n/2);','int len=stoi(getenv("LENGTH"));Plan p(id,len);'),
 ('in.data(),4*n','in.data(),8*len'),('in.data()+n/2','in.data()+len'),('j<n-1','j<2*len-1'),('<<n-1','<<2*len-1'))
edit('scipy_row.py',('t=int(m[-1])','t=int(m[-1]);length=int(os.environ["LENGTH"])'),('[:-1]','[:2*length-1]'),('{n-1}','{2*length-1}'))
edit('bench.cpp',('tile==16384','tile==16384 || tile==65536'),
 ('cap=min(cap,CPU_COUNT(&avail));','''cap=min(cap,CPU_COUNT(&avail));
 if(m=="AUTO"){
   if(getenv("H_CPUS"))cap=min(cap,stoi(getenv("H_CPUS")));
   if(cap<1)return 43;
   t=(cap>=4 && n>=131072)?4:1;
   tile=t==4?16384:4096;
 }'''),
 ('if(m=="K1"||m=="K4"','if(m=="AUTO"||m=="K1"||m=="K4"'))
edit('bench.cpp',('#include "kernel.hpp"', '#include "kernel.hpp"\n#include "selector.hpp"'),
 ('if(m=="AUTO"){','''if(m=="FAST"||m=="ECO"){
   if(getenv("H_CPUS"))cap=min(cap,stoi(getenv("H_CPUS")));
   if(cap<1)return 43;
   const auto mode=m=="FAST"?me033n::Priority::speed:me033n::Priority::cpu;
   const auto choice=me033n::select(n,cap,mode);
   t=choice.workers;
   tile=choice.tile;
 }else if(m=="AUTO"){'''),
 ('if(m=="AUTO"||m=="K1"', 'if(m=="FAST"||m=="ECO"||m=="AUTO"||m=="K1"'))
edit('bench.cpp',('if(m=="FAST"||m=="ECO"){','''if(m=="BAL"){
   if(getenv("H_CPUS"))cap=min(cap,stoi(getenv("H_CPUS")));
   if(cap<1)return 43;
   t=cap>=4?4:(cap>=2?2:1);
 }else if(m=="FAST"||m=="ECO"){'''),
 ('if(m=="FAST"||m=="ECO"||m=="AUTO"', 'if(m=="BAL"||m=="FAST"||m=="ECO"||m=="AUTO"'),
 ('double costs[5]={};','''double costs[5]={};
 double cal_us=0,cal_cpu=0,scores[5]={};
 if(m=="BAL"){
   auto begin=Clock::now();double c0=cpu();
   if(cap>=2){
     mt19937 gen((seed+2000*session+10000*op+n)^0x80000000u);
     for(auto& z:u)z=int(gen()%21)-10;
     for(auto& z:v)z=int(gen()%21)-10;
   }
   t=me033o::calibrate(cap,(seed+session+op)%3,[&](int workers,size_t block){
      double c1=cpu();auto tic=Clock::now();
      linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,workers,l,block);
      double dt=us(tic);
      return me033o::score(dt,cpu()-c1);
   },scores);
   tile=me033o::tile(t);
   cal_cpu=cpu()-c0;cal_us=us(begin);
 }'''),
 ('<<event<<',"""<<event<<','<<cal_us<<','<<cal_cpu<<','<<scores[1]<<','<<scores[2]<<','<<scores[4]<<"""))
edit('kernel.hpp',('static void linear_k(', 'template<bool two=false> static void linear_k('),
 ('int threads,size_t actual,size_t tile){','''int requested,size_t actual,size_t limit){
 const int threads=two?2:requested;
 const size_t tile=two?16384:limit;'''))
edit('bench.cpp',('if(m=="BAL"){\n   if(getenv','''double read_us=0,write_us=0;
 if(m=="B2"||m=="LITE"||m=="CACHE"||m=="BAL"){
   if(getenv'''),
 ('t=cap>=4?4:(cap>=2?2:1);','''t=cap>=4?4:(cap>=2?2:1);
   if(m=="B2")t=cap>=2?2:1;
   if(m=="LITE")t=me033p::lite(n,cap);
   if(m=="CACHE"){
      auto r0=Clock::now();
      key="p1-035-"+to_string(l)+"-"+identity(n,op,avail,cap);
      profile="p1-"+to_string(n)+"-"+to_string(op);
      hit=me033p::load_choice(profile,key,cap,t);
      read_us=us(r0);
   }
   tile=me033o::tile(t);'''),
 ('if(m=="BAL"){\n   auto begin','''if(m=="BAL"||(m=="CACHE"&&!hit)){
   auto begin'''),
 ('cal_cpu=cpu()-c0;', '''if(m=="CACHE"){
      auto w0=Clock::now();
      save_profile(profile,key,t,cap==1?1:scores[t]);
      write_us=us(w0);
   }
   cal_cpu=cpu()-c0;'''),
 ('if(m=="BAL"||m=="FAST"', 'if(m=="B2"||m=="LITE"||m=="CACHE"||m=="BAL"||m=="FAST"'),
 ('linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,t,l,tile);','''if(t==2)linear_k<true>(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,t,l,tile);
 else linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,t,l,tile);'''),
 ('linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,workers,l,block);','''if(workers==2)linear_k<true>(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,workers,l,block);
      else linear_k(*plan,a.data(),b.data(),u.data(),v.data(),out.data(),op==2,workers,l,block);'''),
 ('<<scores[4]<<',"""<<scores[4]<<','<<read_us<<','<<write_us<<"""))
edit('bench.cpp',('double read_us=0,write_us=0;', '''double read_us=0,write_us=0;
 string layout=ref?"REF":getenv("LAYOUT");
 string topology=getenv("TOPOLOGY");
 bool spread=layout=="SPREAD"||layout=="T4"||layout=="CACHE";
 if(spread){
   assert(sscanf(topology.c_str(),"%d,%d,%d,%d",&qcpu[0],&qcpu[1],&qcpu[2],&qcpu[3])==4);
   qpin=layout!="SPREAD";
 }'''),
 ('key="p1-035-"+','key="q1-035-"+topology+"-"+'),
 ('int i=0;i<CPU_SETSIZE && CPU_COUNT(&mask)<(adaptive&&hit?4:t);i++)if(CPU_ISSET(i,&cp))CPU_SET(i,&mask);',
 '''int i=0;i<CPU_SETSIZE && CPU_COUNT(&mask)<(layout=="FREE"?cap:t);i++){
   assert(!spread||i<4);int id=spread?qcpu[i]:i;
   assert(!spread||CPU_ISSET(id,&cp));
   if(CPU_ISSET(id,&cp))CPU_SET(id,&mask);
 }'''),
 ('assert(CPU_COUNT(&mask)==(adaptive&&hit?4:t));','assert(CPU_COUNT(&mask)==(layout=="FREE"?cap:t));'))
edit('kernel.hpp',('template<bool two=false>', '''static int qcpu[4];
static bool qpin=false;
static void bind_worker(){
 static thread_local int bound=-1;
 int id=qcpu[omp_get_thread_num()];
 if(bound==id)return;
 cpu_set_t mask;CPU_ZERO(&mask);CPU_SET(id,&mask);
 assert(!sched_setaffinity(0,sizeof(mask),&mask));
 assert(sched_getcpu()==id);
 bound=id;
}
template<bool two=false>'''),
 ('#pragma omp parallel num_threads(threads) if(threads>1)\n {', '''#pragma omp parallel num_threads(threads) if(threads>1)
 {
 if(qpin)bind_worker();'''))
edit('bench.cpp', ('if(m=="B2")t=cap>=2?2:1;', '''if(m=="B2"){
     if(layout=="SPREAD") t=cap>=2?2:1;
     else {
       using me033r::Goal;
       assert(layout=="RVEL"||layout=="REQ"||layout=="RCPU");
       Goal goal=layout=="RVEL"?Goal::latency:(layout=="REQ"?Goal::balanced:Goal::cpu);
       auto choice=me033r::choose(n,cap,goal);
       t=choice.workers;
       tile=choice.tile;
       spread=choice.spread;
       if(spread)assert(sscanf(topology.c_str(),"%d,%d,%d,%d",&qcpu[0],&qcpu[1],&qcpu[2],&qcpu[3])==4);
     }
   }'''),
 ('tile=me033o::tile(t);','if(m!="B2"||layout=="SPREAD")tile=me033o::tile(t);'))
edit('bench.cpp',
 ('n<=1u<<22','n<=1u<<23'),
 ('uint64_t psi=power(3,(P-1)/(2*n));','''assert((P-1)%n==0 && 100ULL*l<=P/2);
 assert(!hex || (P-1)%(2*n)==0);
 uint64_t psi=(P-1)%(2*n)==0?power(3,(P-1)/(2*n)):0;'''),
 ('assert(layout=="RVEL"', 'assert(layout=="RMEM"||layout=="RVEL"'),
 ('layout=="REQ"?Goal::balanced','(layout=="REQ"||layout=="RMEM")?Goal::balanced'),
 ('vector<int32_t> u(l),v(l),out(n),expected(n);','''const bool reuse=layout=="RMEM";
 vector<int32_t> u(l),v(l),result(reuse?0:n),expected(n);'''),
 ('double workspace=us(ws);','''// b is dead after the pointwise product. The final stage runs after an OpenMP barrier.
 int32_t* output=reuse?reinterpret_cast<int32_t*>(b.data()):result.data();
 double workspace=us(ws);'''),
 ('out.data()', 'output'),('out[','output['),
 ('for(int rep=0;rep<8;rep++){','''int count=(n==(1u<<23) && (layout=="REQ"||reuse))?32:8;
 for(int rep=0;rep<count;rep++){'''),
 ('100*rep+','100*(rep%8)+'),('file="ref"+to_string(rep)','file="ref"+to_string(rep%8)'))
# For a compact N-point plan, build all tables through N/2, then store
# only odd powers of the primitive N-th root in the last N/4 slots.
edit('deps/n0921e.inc',
 ('explicit Plan(size_t size,int threads,bool inverse=false):n(size)', 'bool packed=false; explicit Plan(size_t size,int threads,bool inverse=false,bool pack=false):n(size)'),
 ('new uint32_t[size-1]', 'new uint32_t[(pack?size+size/2:size)-1]'),
 ('simd(supports()) {','''simd(supports()) {
  packed=pack;
  if(pack){
    assert(!inverse && simd && n>=4096);
    const size_t count=n/2;
    const uint32_t odd=power(G,(P-1)/(2*n)),step=mul(odd,odd);
    #pragma omp parallel for schedule(static) num_threads(threads) if(threads>1)
    for(long long i=0;i<(long long)count;i+=8192){
      const size_t j=i;
      root_block(roots.get()+n-1+j,quot.get()+n-1+j,std::min(size_t(8192),count-j),mul(odd,power(step,j)),step);
    }
  }'''))
edit('kernel.hpp',('template<bool two=false>', '''static inline __m256i outer8(const uint32_t* table,size_t l,size_t j,bool packed){
 if(!packed)return ld(table+l-1+j);
 auto even=_mm_loadu_si128((const __m128i*)(table+l/2-1+j/2));
 auto odd=_mm_loadu_si128((const __m128i*)(table+l-1+j/2));
 return _mm256_set_m128i(_mm_unpackhi_epi32(even,odd),_mm_unpacklo_epi32(even,odd));
}
template<bool two=false>'''),
 ('ld(r+l-1+j)','outer8(r,l,j,p.packed)'),('ld(q+l-1+j)','outer8(q,l,j,p.packed)'),
 ('r[l-1+i]','r[p.packed?((i%2?l:l/2)-1+i/2):l-1+i]'))
edit('bench.cpp',
 ('assert(layout=="RMEM"', 'assert(layout=="RVEL-M"||layout=="RMEM2"||layout=="RMEM"'),
 ('Goal goal=layout=="RVEL"?','Goal goal=(layout=="RVEL-M"||layout=="RVEL")?'),
 ('layout=="REQ"||layout=="RMEM"', 'layout=="REQ"||layout=="RMEM2"||layout=="RMEM"'),
 ('double read_us=0,write_us=0;', 'auto storage=me033t::Storage::separate; double read_us=0,write_us=0;'),
 ('auto choice=me033r::choose(n,cap,goal);','''auto decision=me033t::select(n,cap,goal,layout=="RMEM2"?me033t::Storage::compact:
    (layout=="RVEL-M"||layout=="RMEM")?me033t::Storage::reuse:me033t::Storage::separate);
       auto choice=decision.team;storage=decision.storage;'''),
 ('plan=make_unique<Plan>(n,t);','''bool compact=storage==me033t::Storage::compact;
 plan=make_unique<Plan>(compact?n/2:n,t,false,compact);
 if(compact){plan->n=n;plan->inv_n=power(uint32_t(n),P-2);}'''),
 ('const bool reuse=layout=="RMEM";','const bool reuse=storage!=me033t::Storage::separate;'),
 ('(layout=="REQ"||reuse)', '(layout=="RVEL"||reuse)'))
