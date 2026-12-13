#pragma once
#include <cstddef>
namespace me033n {
enum class Priority { speed, cpu };
struct Choice { int workers; std::size_t tile; };
// Caller validates power-of-two N and available CPUs >= 1.
constexpr Choice select(std::size_t n,int available,Priority mode) {
    return mode==Priority::speed && available>=4 && n>=32768
        ? Choice{4,16384} : Choice{1,65536};
}
static_assert(select(16384,4,Priority::speed).workers==1);
static_assert(select(32768,4,Priority::speed).workers==4);
static_assert(select(32768,3,Priority::speed).tile==65536);
static_assert(select(524288,4,Priority::cpu).workers==1);
}

#include <algorithm>
#include <limits>
namespace me033o {
constexpr double score(double wall,double cpu){return wall+0.35*cpu;}
constexpr size_t tile(int t){return t==1?65536:16384;}
template<class Trial>
int calibrate(int cap,int offset,Trial trial,double (&scores)[5]){
    int arms[]={1,2,4};
    int count=cap>=4?3:(cap>=2?2:1);
    if(count==1)return 1;
    double samples[5][3]={};
    // Warm up each arm, then rotate order over three timed rounds.
    for(int r=0;r<=3;r++)for(int i=0;i<count;i++){
        int t=arms[(offset+r+i)%count];
        double s=trial(t,tile(t));
        if(r)samples[t][r-1]=s;
    }
    int best=1;
    for(int i=0;i<count;i++){
        int t=arms[i];
        std::sort(samples[t],samples[t]+3);
        scores[t]=samples[t][1];
        if(scores[t]<scores[best])best=t;
    }
    return best;
}
}

namespace me033p {
constexpr int lite(size_t n, int cap){return cap>=2 && n>=32768 ? 2 : 1;}
static_assert(lite(16384,4)==1 && lite(32768,4)==2 && lite(524288,1)==1);
static bool load_choice(const std::string& path,const std::string& key,int cap,int& t){
    std::ifstream f(path);
    std::string stored,extra;
    int k=0; double score=0;
    if(!(f>>stored>>k>>score) || stored!=key || k>cap ||
       !(k==1||k==2||k==4) || !std::isfinite(score) || score<=0 || (f>>extra))return false;
    t=k;
    return true;
}
}

namespace me033r {
enum class Goal { latency, balanced, cpu };
struct Decision {int workers; size_t tile; bool spread;};
constexpr Decision choose(size_t n,int budget,Goal goal){
    if(budget<1)return {0,0,false};
    if(goal==Goal::cpu || budget<2 || n<32768)return {1,65536,false};
    if(goal==Goal::latency && budget>=4 && n>=65536)return {4,16384,false};
    return {2,16384,true};
}
static_assert(choose(8192,4,Goal::latency).workers==1);
static_assert(choose(32768,4,Goal::latency).spread);
static_assert(choose(65536,4,Goal::latency).workers==4);
static_assert(choose(65536,3,Goal::latency).spread);
static_assert(choose(65536,1,Goal::balanced).workers==1);
static_assert(choose(65536,4,Goal::balanced).spread);
static_assert(choose(65536,4,Goal::cpu).workers==1);
static_assert(choose(65536,0,Goal::cpu).workers==0);
}

namespace me033t {
// The second workspace becomes the output only after the pointwise stage.
enum class Storage { separate, reuse, compact };
struct Decision {me033r::Decision team; Storage storage;};
constexpr Decision select(size_t n,int cap,me033r::Goal goal,Storage mode){
 return {me033r::choose(n,cap,goal),mode};
}
}
