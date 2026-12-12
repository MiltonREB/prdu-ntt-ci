from pathlib import Path
p=Path('shared.cpp')
s=p.read_text()
p.write_text(s+"""
extern "C" int prdu_shared_call(unsigned block,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned workers,unsigned* used){
    unsigned saved=override_block;bool prior=compact;
    override_block=block;compact=true;
    int rc=me032o_batch(op,n,count,a,b,out,rows,workers,used);
    override_block=saved;compact=prior;
    return rc;
}
""")
Path('o.map').write_text(Path('o.map').read_text().replace('global:', 'global: prdu_shared_call;'))
