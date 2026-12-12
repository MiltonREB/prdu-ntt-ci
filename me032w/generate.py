from pathlib import Path
s=Path('v.cpp').read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('struct Arena {','''thread_local bool enable_reuse=false,last_hit=false;
struct Arena {
    std::vector<int64_t> snapshot;
    bool valid_b=false;''')
edit('bool wide;\n    template<size_t block,bool sync>', 'bool wide,reuse;\n    template<size_t block,bool sync>')
edit('if(b)encode_block','if(b && !reuse)encode_block')
edit('if(b)std::fill(b+start','if(b && !reuse)std::fill(b+start')
edit('g.execute(a,b,dst,n);','g.execute(a,b,dst,n,reuse);')
edit('int64_t* dst,size_t n) const {','int64_t* dst,size_t n,bool reuse) const {')
edit('if(b)init(plan,b,lo,hi);','if(b && !reuse)init(plan,b,lo,hi);')
edit('stage<true>(a,b,l/4,true)','stage<true>(a,reuse?nullptr:b,l/4,true)')
edit('local<true>(b+k);','if(!reuse)local<true>(b+k);')
edit('(workers!=2 && workers!=4) || omp_in_parallel() || omp_get_num_procs()<2','(workers!=1 && workers!=2 && workers!=4) || omp_in_parallel()')
edit('unsigned team=workers==4 && omp_get_num_procs()>=4?4:2;', 'unsigned team=workers==4 && omp_get_num_procs()>=4?4:(workers>=2 && omp_get_num_procs()>=2?2:1);')
edit('    Job job{*arena,op,n,N,x,y,out,bool(me032i_backend())};','''    // Check values after validating the full input and layout. The DIF of y
    // is identical for product and cross-correlation, since only x reverses.
    const bool cacheable=enable_reuse && count==1 && op!=0;
    bool reuse=cacheable && arena->valid_b && arena->snapshot.size()==n &&
        std::equal(arena->snapshot.begin(),arena->snapshot.end(),y);
    arena->valid_b=false;
    if(cacheable && !reuse){
        try{arena->snapshot.assign(y,y+n);}catch(...){return fallback();}
    }
    Job job{*arena,op,n,N,x,y,out,bool(me032i_backend()),reuse};''')
edit('    for(size_t r=0;r<count;r++){rows[r].status=0;', '''    arena->valid_b=cacheable;
    last_hit=reuse;
    for(size_t r=0;r<count;r++){rows[r].status=0;''')
Path('w.cpp').write_text(s+'\n'+(Path(__file__).parent/'dispatch.inc').read_text())
