from pathlib import Path
s=Path('z.cpp').read_text().replace('me032z_', 'me033a_')
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('struct HistoryY {','''// Single-row PRDU_SPEED schedule from me032p/policy.cpp (V).
// Count only calls which actually compute without caching.
struct VSchedule {
    unsigned step=0,chosen=0;
    double samples[2][3]={};
    unsigned next() const {
        if(chosen)return chosen;
        unsigned k=step;
        unsigned id=k==0?1:((k-1)^((k-1)>>1))&1u;
        return id?16384:4096;
    }
    void observe(double us){
        if(chosen)return;
        if(step)samples[next()==16384][(step-1)/2]=us;
        if(++step==7){
            for(auto& row:samples)std::sort(row,row+3);
            chosen=samples[1][1]<samples[0][1]*0.98?16384:4096;
        }
    }
};
thread_local VSchedule v_schedule;
thread_local bool use_v=false,delayed=false;
struct HistoryY {''')
edit('bool keep=length!=n || previous_hit || same;', 'bool keep=(!delayed && length!=n) || previous_hit || same;')
edit('last_block_z=cacheable?4096:tune_z.next();','''use_v=!cacheable && workers>1 && omp_get_num_procs()>=2;
    last_block_z=cacheable?4096:(use_v?v_schedule.next():tune_z.next());''')
edit('tune_z.observe(std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count());','''double us=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
        if(use_v)v_schedule.observe(us);else tune_z.observe(us);''')
edit('tune_z={};tune_z.n=n;', 'v_schedule={};tune_z={};tune_z.n=n;')
edit('tune_z={};last_block_z=0;', 'tune_z={};last_block_z=0;v_schedule={};use_v=false;')
edit('extern "C" int me033a_batch(ARGS,size_t limit){','''extern "C" int me033a_vroute(){return use_v;}
static int dispatch33(ARGS,size_t limit,bool wait){
    if(wait!=delayed){me033a_clear();delayed=wait;}
    use_v=false;''')
s+='''
extern "C" int me033a_batch(ARGS,size_t limit){return dispatch33(VALUES,limit,false);}
extern "C" int me033a_delayed(ARGS,size_t limit){return dispatch33(VALUES,limit,true);}
'''
Path('a.cpp').write_text(s)
