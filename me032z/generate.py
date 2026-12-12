from pathlib import Path
s=Path('y.cpp').read_text().replace('me032y_', 'me032z_')
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('std::vector<int64_t> snapshot;', 'std::vector<int16_t> snapshot;')
edit('std::vector<int64_t>().swap(arena->snapshot)', 'std::vector<int16_t>().swap(arena->snapshot)')
edit('arena?8*arena->snapshot.capacity()', 'arena?2*arena->snapshot.capacity()')
edit('enable_reuse=n<=limit/8;', 'enable_reuse=n<=limit/2;')
edit('&& history_y.admit(y,n)', '&& ay<=32767 && history_y.admit(y,n)')
edit('struct HistoryY {','''struct TuneZ {
    unsigned cap=0,op=0,block=4096,step=0,slow=0;
    size_t n=0;
    double cost[2][2]={},reference=0;
    unsigned next(){
        if(step<4)block=(step==0 || step==3)?4096:16384;
        return block;
    }
    void observe(double us){
        if(step<4){
            unsigned i=block==4096?0:1;
            cost[i][step/2]=us;
            if(++step==4){
                double a=cost[0][0]+cost[0][1], b=cost[1][0]+cost[1][1];
                block=b<a*0.97?16384:4096;
                reference=(block==4096?a:b)*0.5;
            }
        }else{
            slow=us>reference*1.15?slow+1:0;
            if(slow>=2){step=slow=0;block=4096;}
        }
    }
};
thread_local TuneZ tune_z;
thread_local unsigned last_block_z=0;
struct HistoryY {''')
edit('arena.reset();history_y={};last_hit=false;', 'arena.reset();history_y={};last_hit=false;tune_z={};last_block_z=0;')
edit('extern "C" int me032z_hit()', 'extern "C" unsigned me032z_block(){return last_block_z;}\nextern "C" int me032z_hit()')
edit('    int rc=prdu_shared_call(4096,VALUES);','''    if(tune_z.n!=n || tune_z.cap!=cap || tune_z.op!=op){
        tune_z={};tune_z.n=n;tune_z.cap=cap;tune_z.op=op;
    }
    // Only time uncached calls. A cached spectrum always uses the 4096 layout.
    auto start=std::chrono::steady_clock::now();
    int rc=prdu_shared_call(4096,VALUES);
    if(!rc && last_block_z && !me032z_bytes()){
        tune_z.observe(std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count());
    }''')
edit('    if((history_y.length','    last_block_z=0;\n    if((history_y.length')
edit('    arena->valid_b=false;', '''    last_block_z=cacheable?4096:tune_z.next();
    override_block=last_block_z;
    arena->valid_b=false;''')
Path('z.cpp').write_text('#include <chrono>\n'+s)
