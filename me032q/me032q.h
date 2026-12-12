#pragma once
#include "me032p_policy.h"
#ifdef __cplusplus
extern "C" {
#endif
enum { Q_LATENCY=0, Q_EFFICIENT=1, Q_SERIAL=2 };
enum { Q_J=0, Q_O=1, Q_P0=2, Q_P1=3 };
int me032q_route(unsigned mode,unsigned op,size_t n,size_t count,unsigned cap);
int me032q_batch(unsigned mode,unsigned op,size_t n,size_t count,const int64_t* a,
 const int64_t* b,int64_t* out,IResult* rows,unsigned cap,unsigned* used);
#ifdef __cplusplus
}
#endif
