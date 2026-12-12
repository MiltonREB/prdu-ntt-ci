#pragma once
#include "me032g.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Same argument contract and result codes as G with n <= 4194304. */
int me032t_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*);
int me032ta_batch(unsigned,size_t,size_t,const int64_t*,const int64_t*,int64_t*,GResult*,unsigned,unsigned*);
int me032t_lanes(void);
#ifdef __cplusplus
}
#endif
