from pathlib import Path
root=Path(__file__).resolve().parent
out=(root.parent/'me032t/output.inc').read_text().split('static VEC void decode_pair')[0]
fast=Path('fast.inc').read_text()
fast=fast[:fast.index('    for(;len>16')]+ '}\n'
fast=fast.replace('padded_dif(const Plan& plan,std::vector<uint32_t>& a,size_t n)','first16(const Plan& plan,uint32_t* a,size_t lo,size_t hi)')
fast=fast.replace('    std::fill(a.begin()+n,a.begin()+half,0);','').replace('a.data()','a')
for end in ('half','h'):
    fast=fast.replace('i=0;i<'+end+';','i=lo;i<hi;')
assert fast.count('i=lo;i<hi;')==2
team=Path('team.inc').read_text()
i=team.index('        size_t len=N;')
j=team.index('        const size_t first=',i)
team=team[:i]+'''        size_t len=(__builtin_ctzl(N)&1)?N/2:N;
        size_t span=len==N?N/4:N/2;
        size_t lo=cut(span,tid,16),hi=cut(span,tid+1,16);
        auto init=wide?first16:first8;
        init(plan,a,lo,hi);
        if(b)init(plan,b,lo,hi);
        if constexpr(sync){
#pragma omp barrier
        }
        for(size_t l=span;l>chunk;l/=4)stage<true>(a,b,l/4,true);
'''+team[j:]
s=Path('shared.cpp').read_text()
s=s.replace('#include "team.inc"',out+fast+(root/'parallel.inc').read_text()+team)
s=s.replace('(N-n)','(N/2-n)')
assert s.count('(N/2-n)')==2
i=s.index('        size_t span=b?')
j=s.index('    template<size_t block> void run',i)
s=s[:i]+'''        finish(a,dst,N,n,b!=nullptr,t,nt,plan.inv_n);
    }
'''+s[j:]
Path('u.cpp').write_text(s)
