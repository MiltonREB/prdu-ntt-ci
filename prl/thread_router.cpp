// PRL-03: conservative native per-process thread eligibility, not a performance prediction.
#include <algorithm>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>
#include <cstdlib>
#if defined(_WIN32)
#define NOMINMAX
#include <windows.h>
#elif defined(__linux__)
#include <sched.h>
#include <unistd.h>
#endif
struct Resources {unsigned logical, affinity, quota, eligible; bool quota_known;};
static unsigned min_positive(unsigned a,unsigned b){return b?std::min(a,b):a;}
Resources detect(unsigned requested) {
    unsigned logical=std::thread::hardware_concurrency();
    if (!logical) logical=1;
    unsigned affinity=logical,quota=0; bool known=false;
#if defined(_WIN32)
    DWORD_PTR mask=0, system=0;
    if(GetProcessAffinityMask(GetCurrentProcess(),&mask,&system)){
        unsigned n=0;while(mask){n+=unsigned(mask&1);mask>>=1;}
        if(n) affinity=n;
    }
#elif defined(__linux__)
    cpu_set_t mask;CPU_ZERO(&mask);
    if(sched_getaffinity(0,sizeof(mask),&mask)==0 && CPU_COUNT(&mask)>0) affinity=unsigned(CPU_COUNT(&mask));
    std::ifstream v2("/sys/fs/cgroup/cpu.max");std::string q;unsigned long long period=0;
    if(v2>>q>>period && period){
        if(q=="max"){known=true;}
        else {try {auto x=std::stoull(q);quota=unsigned(std::max(1ULL,x/period));known=true;}catch(...){}}
    }
    if(!known){
        std::ifstream qf("/sys/fs/cgroup/cpu/cpu.cfs_quota_us"),pf("/sys/fs/cgroup/cpu/cpu.cfs_period_us");
        long long q1=0,p1=0;
        if(qf>>q1 && pf>>p1 && p1>0){known=true;if(q1>0)quota=unsigned(std::max(1LL,q1/p1));}
    }
#endif
    unsigned eligible=std::max(1u,std::min({logical,affinity,std::max(1u,requested)}));
    eligible=min_positive(eligible,quota);
    return {logical,affinity,quota,eligible,known};
}
int main(int argc,char**argv){
    unsigned cap=4;
    if(argc>2)return 2;
    if(argc==2){try{std::string s=argv[1];size_t pos=0;auto n=std::stoul(s,&pos);if(pos!=s.size()||n<1||n>4)return 2;cap=unsigned(n);}catch(...){return 2;}}
    auto r=detect(cap);
    std::cout<<"{\"logical\":"<<r.logical<<",\"affinity\":"<<r.affinity<<",\"quota\":"<<r.quota<<",\"quota_known\":"<<(r.quota_known?"true":"false")<<",\"eligible\":"<<r.eligible<<"}\n";
}
