from pathlib import Path
root=Path(__file__).parent
s=Path('u.cpp').read_text()
a=(root/'butterfly.inc').read_text()
b=a.replace('VEC','__attribute__((target("avx512f,avx2")))').replace('end8','end16').replace('send8','send16').replace('j+=8','j+=16').replace('_mm256','_mm512').replace('ld(','h512::read(').replace('mulv(','h512::times(')
b=b.replace('addv(','vadd(').replace('subv(','vsub(')
wide="""
__attribute__((target("avx512f,avx2"))) static inline h512::Z vadd(h512::Z a,h512::Z b){return h512::reduce(h512::plus(a,b));}
__attribute__((target("avx512f,avx2"))) static inline h512::Z vsub(h512::Z a,h512::Z b){return h512::reduce(h512::minus(h512::plus(a,_mm512_set1_epi32(P)),b));}
"""
i=s.index('static VEC void finish(')
j=s.index('template<size_t chunk,bool sync> struct Team',i)
s=s[:i]+(root/'final.inc').read_text()+wide+a+b+s[j:]
s=s.replace('void execute(uint32_t* a,uint32_t* b)','void execute(uint32_t* a,uint32_t* b,int64_t* dst,size_t n)')
i=s.index('        for(size_t h=chunk;h<len;')
j=s.index('    }\n};',i)
s=s[:i]+'''        size_t last=(len==N)?N/4:N/2;
        for(size_t h=chunk;h<last;h*=4)stage<false>(a,nullptr,h,true);
        auto f=wide ? (b ? (len==N?end16<true,true>:end16<true,false>)
                         : (len==N?end16<false,true>:end16<false,false>))
                    : (b ? (len==N?end8<true,true>:end8<true,false>)
                         : (len==N?end8<false,true>:end8<false,false>));
        f(plan,a,dst,n,cut(last,tid,16),cut(last,tid+1,16));
''' +s[j:]
old='g.execute(a,b);\n        finish(a,dst,N,n,b!=nullptr,t,nt,plan.inv_n);'
assert old in s
Path('v.cpp').write_text(s.replace(old,'g.execute(a,b,dst,n);'))
