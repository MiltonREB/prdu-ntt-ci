from pathlib import Path
s=Path('w.cpp').read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('thread_local bool enable_reuse', '''struct HistoryY {
    size_t length=0;
    int64_t sample[9]={};
    bool previous_hit=false;
    bool admit(const int64_t* y,size_t n){
        bool same=length==n;
        for(size_t j=0;j<9;j++){
            auto v=y[j*(n-1)/8];
            same &= sample[j]==v;
            sample[j]=v;
        }
        bool keep=length!=n || previous_hit || same;
        length=n;
        return keep;
    }
};
thread_local HistoryY history_y;
thread_local bool enable_reuse''')
edit('const bool cacheable=enable_reuse && count==1 && op!=0;', '''const bool cacheable=enable_reuse && count==1 && op!=0 && history_y.admit(y,n);
    if(!cacheable && arena->snapshot.capacity())std::vector<int64_t>().swap(arena->snapshot);''')
edit('last_hit=reuse;', 'last_hit=reuse;history_y.previous_hit=reuse;')
s=s[:s.index('extern "C" int me032w_hit()')]+'''
extern "C" int me032y_hit(){return last_hit;}
extern "C" size_t me032y_bytes(){return arena?8*arena->snapshot.capacity():0;}
extern "C" void me032y_clear(){arena.reset();history_y={};last_hit=false;}
extern "C" int me032y_batch(ARGS,size_t limit){
    last_hit=false;
    if((history_y.length && history_y.length!=n) || me032y_bytes()>limit)me032y_clear();
    if(rows!=1 || (op!=1 && op!=2) || n<65536 || n>4194304 ||
       (cap!=1 && cap!=2 && cap!=4)){
        me032y_clear();
        return me032v_batch(VALUES);
    }
    enable_reuse=n<=limit/8;
    if(!enable_reuse)history_y={};
    int rc=prdu_shared_call(4096,VALUES);
    enable_reuse=false;
    return rc;
}
'''
Path('y.cpp').write_text(s)
